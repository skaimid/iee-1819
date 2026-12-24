"""
Exact 3D Vector Snell's-Law Ray-Tracing Engine for IEE 1819-B Replica (Approach B).

NO paraxial shortcuts:
- Exact 3D ray-sphere surface intersections with real lens center/edge thickness.
- Exact 3D ray-plane intersections for arbitrarily tilted prism/wedge facets, masks, and screens.
- Exact 3D vector Snell's law with Total Internal Reflection (TIR) detection and Fresnel transmittance.
- Exact 3D pyramidal-frustum / rectangular honeycomb baffle clipping (4-plane slab test).
- Real optical material dispersion (N-BK7, PMMA, Polycarbonate) at F/d/C wavelengths.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple, List
import numpy as np


# ---------------------------------------------------------------------------
# Optical Materials (Refractive Index at 486.1nm F, 587.6nm d, 656.3nm C)
# ---------------------------------------------------------------------------
MATERIALS = {
    "AIR": {"n_d": 1.000277, "n_F": 1.000279, "n_C": 1.000276, "V_d": 89.3},
    "N-BK7": {"n_d": 1.51680, "n_F": 1.52238, "n_C": 1.51432, "V_d": 64.17},
    "PMMA": {"n_d": 1.49170, "n_F": 1.49780, "n_C": 1.48920, "V_d": 57.4},
    "PC": {"n_d": 1.58550, "n_F": 1.59940, "n_C": 1.57990, "V_d": 29.9},
    "N-SF11": {"n_d": 1.78472, "n_F": 1.80645, "n_C": 1.77599, "V_d": 25.76},
}


def get_index(material: str, band: str = "d") -> float:
    """Return refractive index for material ('N-BK7', 'PMMA', 'PC', 'AIR') and spectral line ('F','d','C')."""
    return MATERIALS[material][f"n_{band}"]


# ---------------------------------------------------------------------------
# Ray Bundle Container
# ---------------------------------------------------------------------------
@dataclass
class RayBatch:
    """Vectorized bundle of 3D rays."""
    P: np.ndarray        # (N, 3) ray origins [mm]
    D: np.ndarray        # (N, 3) unit ray direction vectors
    valid: np.ndarray    # (N,) bool mask of active (unblocked, non-TIR) rays
    weight: np.ndarray   # (N,) intensity weight (tracks Fresnel & Lambertian weighting)
    tir_count: int = 0
    clip_count: int = 0

    def copy(self) -> "RayBatch":
        return RayBatch(
            P=self.P.copy(),
            D=self.D.copy(),
            valid=self.valid.copy(),
            weight=self.weight.copy(),
            tir_count=self.tir_count,
            clip_count=self.clip_count,
        )

    @staticmethod
    def create(origins: np.ndarray, directions: np.ndarray, weights: Optional[np.ndarray] = None) -> "RayBatch":
        P = np.asarray(origins, dtype=np.float64)
        D = np.asarray(directions, dtype=np.float64)
        norms = np.linalg.norm(D, axis=1, keepdims=True)
        norms = np.where(norms > 0, norms, 1.0)
        D = D / norms
        N = P.shape[0]
        if weights is None:
            W = np.ones(N, dtype=np.float64)
        else:
            W = np.asarray(weights, dtype=np.float64).copy()
        return RayBatch(P=P, D=D, valid=np.ones(N, dtype=bool), weight=W)


# ---------------------------------------------------------------------------
# Exact 3D Vector Snell's Law + Unpolarized Fresnel Transmittance
# ---------------------------------------------------------------------------
def snell_refract(
    D: np.ndarray,
    N_surf: np.ndarray,
    n1: float,
    n2: float,
    valid: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """
    Exact 3D vector Snell's law refraction.
    D: (M, 3) unit incident directions
    N_surf: (M, 3) unit surface normals (either orientation; flipped automatically against D)
    Returns: (D_out, new_valid, fresnel_T, n_tir)
    """
    D_out = D.copy()
    new_valid = valid.copy()
    fresnel_T = np.ones(len(D), dtype=np.float64)

    idx = np.where(valid)[0]
    if len(idx) == 0:
        return D_out, new_valid, fresnel_T, 0

    I = D[idx]
    N = N_surf[idx].copy()

    # Ensure N opposes I so cos_i = -dot(I, N) >= 0
    dot_in = np.einsum("ij,ij->i", I, N)
    flip = dot_in > 0.0
    N[flip] *= -1.0
    cos_i = np.abs(dot_in)
    cos_i = np.clip(cos_i, 0.0, 1.0)

    eta = n1 / n2
    sin2_i = np.maximum(0.0, 1.0 - cos_i * cos_i)
    sin2_t = (eta * eta) * sin2_i

    tir = sin2_t >= 1.0 - 1e-12
    n_tir = int(np.sum(tir))

    ok = ~tir
    if np.any(tir):
        new_valid[idx[tir]] = False
        fresnel_T[idx[tir]] = 0.0

    if np.any(ok):
        idx_ok = idx[ok]
        I_ok = I[ok]
        N_ok = N[ok]
        ci = cos_i[ok]
        ct = np.sqrt(np.maximum(0.0, 1.0 - sin2_t[ok]))

        T_vec = eta * I_ok + (eta * ci - ct)[:, None] * N_ok
        T_vec /= np.linalg.norm(T_vec, axis=1, keepdims=True)
        D_out[idx_ok] = T_vec

        # Unpolarized Fresnel reflectance (average of s and p polarizations)
        denom_s = n1 * ci + n2 * ct
        rs = np.where(denom_s > 0, (n1 * ci - n2 * ct) / denom_s, 1.0)
        denom_p = n2 * ci + n1 * ct
        rp = np.where(denom_p > 0, (n2 * ci - n1 * ct) / denom_p, 1.0)
        R_fresnel = 0.5 * (rs * rs + rp * rp)
        fresnel_T[idx_ok] = np.clip(1.0 - R_fresnel, 0.0, 1.0)

    return D_out, new_valid, fresnel_T, n_tir


# ---------------------------------------------------------------------------
# Exact 3D Surface Intersections
# ---------------------------------------------------------------------------
def intersect_plane(
    rays: RayBatch,
    point: np.ndarray,
    normal: np.ndarray,
    forward_only: bool = True,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Intersect active rays with plane (X - point) . normal = 0.
    Returns (P_hit, t, hit_mask).
    """
    n = np.asarray(normal, dtype=np.float64)
    n = n / np.linalg.norm(n)
    q0 = np.asarray(point, dtype=np.float64)

    N_rays = len(rays.P)
    P_hit = rays.P.copy()
    t = np.full(N_rays, np.nan, dtype=np.float64)
    hit = np.zeros(N_rays, dtype=bool)

    idx = np.where(rays.valid)[0]
    if len(idx) == 0:
        return P_hit, t, hit

    denom = rays.D[idx] @ n
    ok_d = np.abs(denom) > 1e-12
    idx_d = idx[ok_d]
    if len(idx_d) == 0:
        return P_hit, t, hit

    numer = (q0[None, :] - rays.P[idx_d]) @ n
    t_vals = numer / denom[ok_d]

    if forward_only:
        ok_t = t_vals > -1e-9
    else:
        ok_t = np.ones_like(t_vals, dtype=bool)

    idx_ok = idx_d[ok_t]
    t_ok = t_vals[ok_t]
    t[idx_ok] = t_ok
    P_hit[idx_ok] = rays.P[idx_ok] + t_ok[:, None] * rays.D[idx_ok]
    hit[idx_ok] = True
    return P_hit, t, hit


def propagate_to_z(rays: RayBatch, z_target: float, forward_only: bool = True) -> RayBatch:
    """Propagate rays in free space to flat plane z = z_target."""
    out = rays.copy()
    P_hit, _, hit = intersect_plane(
        out, np.array([0.0, 0.0, z_target]), np.array([0.0, 0.0, 1.0]), forward_only=forward_only
    )
    out.P[hit] = P_hit[hit]
    lost = out.valid & (~hit)
    out.clip_count += int(np.sum(lost))
    out.valid &= hit
    return out


def refract_spherical_surface(
    rays: RayBatch,
    z_vertex: float,
    R: float,
    aperture_radius: float,
    n1: float,
    n2: float,
    center_xy: Tuple[float, float] = (0.0, 0.0),
) -> RayBatch:
    """
    Exact 3D intersection & Snell refraction at a spherical surface.
    - Vertex at (cx, cy, z_vertex)
    - Signed radius R:
        R > 0: center of curvature at z_c = z_vertex + R (convex toward -Z)
        R < 0: center of curvature at z_c = z_vertex + R (convex toward +Z)
        np.isinf(R): flat surface at z = z_vertex
    - Circular clear aperture radius centered at (cx, cy).
    """
    out = rays.copy()
    cx, cy = center_xy
    idx = np.where(out.valid)[0]
    if len(idx) == 0:
        return out

    if np.isinf(R) or abs(R) > 1e8:
        P_hit, _, hit = intersect_plane(
            out, np.array([cx, cy, z_vertex]), np.array([0.0, 0.0, 1.0]), forward_only=True
        )
        r2 = (P_hit[:, 0] - cx) ** 2 + (P_hit[:, 1] - cy) ** 2
        in_ap = hit & (r2 <= aperture_radius ** 2 + 1e-12)
        out.clip_count += int(np.sum(out.valid & (~in_ap)))
        out.valid &= in_ap
        out.P[in_ap] = P_hit[in_ap]
        N_surf = np.tile(np.array([0.0, 0.0, -1.0]), (len(out.P), 1))
        D_out, new_valid, fT, n_tir = snell_refract(out.D, N_surf, n1, n2, out.valid)
        out.D = D_out
        out.valid = new_valid
        out.weight *= fT
        out.tir_count += n_tir
        return out

    # Sphere center C = (cx, cy, z_vertex + R)
    C = np.array([cx, cy, z_vertex + R], dtype=np.float64)
    OC = out.P[idx] - C[None, :]
    D_sub = out.D[idx]

    # |OC + t D|^2 = R^2  =>  t^2 + 2 b t + c = 0
    b = np.einsum("ij,ij->i", OC, D_sub)
    c = np.einsum("ij,ij->i", OC, OC) - R * R
    disc = b * b - c

    hit_sphere = disc >= 0.0
    t_chosen = np.full(len(idx), np.nan, dtype=np.float64)

    if np.any(hit_sphere):
        sq = np.sqrt(np.maximum(0.0, disc[hit_sphere]))
        b_h = b[hit_sphere]
        t1 = -b_h - sq
        t2 = -b_h + sq

        # Correct spherical cap:
        # For R > 0 (convex toward -Z), surface points have z < z_c (i.e. z - z_c < 0)
        # For R < 0 (convex toward +Z), surface points have z > z_c (i.e. z - z_c > 0)
        # In both cases, (z_hit - z_c) * R < 0
        P_sub = out.P[idx[hit_sphere]]
        Dz_sub = D_sub[hit_sphere, 2]
        z1 = P_sub[:, 2] + t1 * Dz_sub
        z2 = P_sub[:, 2] + t2 * Dz_sub

        cap1 = ((z1 - C[2]) * R < 0.0) & (t1 > -1e-6)
        cap2 = ((z2 - C[2]) * R < 0.0) & (t2 > -1e-6)

        # Pick positive forward root on the correct cap (if both, smallest positive)
        t_sel = np.where(cap1 & cap2, np.minimum(t1, t2), np.where(cap1, t1, np.where(cap2, t2, np.nan)))
        t_chosen[hit_sphere] = t_sel

    ok = np.isfinite(t_chosen)
    idx_ok = idx[ok]
    t_ok = t_chosen[ok]

    P_hit_ok = out.P[idx_ok] + t_ok[:, None] * out.D[idx_ok]
    r2_ok = (P_hit_ok[:, 0] - cx) ** 2 + (P_hit_ok[:, 1] - cy) ** 2
    in_ap_ok = r2_ok <= aperture_radius ** 2 + 1e-12

    # Update validity & positions
    keep_mask = np.zeros(len(out.P), dtype=bool)
    keep_mask[idx_ok[in_ap_ok]] = True
    out.clip_count += int(np.sum(out.valid & (~keep_mask)))
    out.valid &= keep_mask
    out.P[idx_ok[in_ap_ok]] = P_hit_ok[in_ap_ok]

    # Exact outward sphere normal = (P_hit - C) / |R|
    N_surf = np.zeros_like(out.P)
    active = np.where(out.valid)[0]
    if len(active) > 0:
        n_vec = out.P[active] - C[None, :]
        n_vec /= np.linalg.norm(n_vec, axis=1, keepdims=True)
        N_surf[active] = n_vec

    D_out, new_valid, fT, n_tir = snell_refract(out.D, N_surf, n1, n2, out.valid)
    out.D = D_out
    out.valid = new_valid
    out.weight *= fT
    out.tir_count += n_tir
    return out


def refract_tilted_plane(
    rays: RayBatch,
    point: np.ndarray,
    normal: np.ndarray,
    n1: float,
    n2: float,
    aperture_rect: Optional[Tuple[float, float, float, float]] = None,
    aperture_circle: Optional[Tuple[float, float, float]] = None,
) -> RayBatch:
    """
    Exact 3D intersection & Snell refraction at a tilted planar surface.
    aperture_rect: optional (xmin, xmax, ymin, ymax) in XY projection.
    aperture_circle: optional (cx, cy, radius) in XY projection.
    """
    out = rays.copy()
    n = np.asarray(normal, dtype=np.float64)
    n = n / np.linalg.norm(n)

    P_hit, _, hit = intersect_plane(out, point, n, forward_only=True)
    in_ap = hit.copy()

    if aperture_rect is not None:
        xmin, xmax, ymin, ymax = aperture_rect
        in_ap &= (
            (P_hit[:, 0] >= xmin - 1e-9)
            & (P_hit[:, 0] <= xmax + 1e-9)
            & (P_hit[:, 1] >= ymin - 1e-9)
            & (P_hit[:, 1] <= ymax + 1e-9)
        )
    if aperture_circle is not None:
        cx, cy, rad = aperture_circle
        in_ap &= ((P_hit[:, 0] - cx) ** 2 + (P_hit[:, 1] - cy) ** 2) <= rad ** 2 + 1e-9

    out.clip_count += int(np.sum(out.valid & (~in_ap)))
    out.valid &= in_ap
    out.P[in_ap] = P_hit[in_ap]

    N_surf = np.tile(n, (len(out.P), 1))
    D_out, new_valid, fT, n_tir = snell_refract(out.D, N_surf, n1, n2, out.valid)
    out.D = D_out
    out.valid = new_valid
    out.weight *= fT
    out.tir_count += n_tir
    return out


def refract_conic_surface(
    rays: RayBatch,
    z_vertex: float,
    R: float,
    k: float,
    aperture_radius: float,
    n1: float,
    n2: float,
    center_xy: Tuple[float, float] = (0.0, 0.0),
) -> RayBatch:
    """
    Exact 3D intersection & Snell refraction at a rotationally symmetric conic (aspheric) surface:
        z(r) = z_vertex + (c * r^2) / (1 + sqrt(1 - (1 + k) * c^2 * r^2)),   c = 1/R
    Equivalently: (z - z_vertex)^2 * (1 + k) - 2*R*(z - z_vertex) + r^2 = 0  (exact quadric!).
    Because a conic of revolution is an EXACT quadratic surface, the ray-surface intersection
    is solved in closed form (exact quadratic formula, zero iterative error) and verified on
    the physical sag branch!
    """
    if abs(k) < 1e-12 or np.isinf(R) or abs(R) > 1e8:
        return refract_spherical_surface(rays, z_vertex, R, aperture_radius, n1, n2, center_xy)

    out = rays.copy()
    cx, cy = center_xy
    idx = np.where(out.valid)[0]
    if len(idx) == 0:
        return out

    P0 = out.P[idx]
    D0 = out.D[idx]
    x0 = P0[:, 0] - cx
    y0 = P0[:, 1] - cy
    z0 = P0[:, 2] - z_vertex
    dx, dy, dz = D0[:, 0], D0[:, 1], D0[:, 2]

    K1 = 1.0 + k
    # F(t) = (x0 + t dx)^2 + (y0 + t dy)^2 + K1*(z0 + t dz)^2 - 2*R*(z0 + t dz) = 0
    A = dx * dx + dy * dy + K1 * dz * dz
    B = 2.0 * (x0 * dx + y0 * dy + K1 * z0 * dz - R * dz)
    C = x0 * x0 + y0 * y0 + K1 * z0 * z0 - 2.0 * R * z0

    disc = B * B - 4.0 * A * C
    t_chosen = np.full(len(idx), np.nan, dtype=np.float64)

    # Handle linear (A ~ 0) and quadratic cases cleanly
    is_lin = np.abs(A) < 1e-14
    if np.any(is_lin):
        ok_l = is_lin & (np.abs(B) > 1e-14)
        t_l = -C[ok_l] / B[ok_l]
        # Verify on physical sag branch
        rl2 = (x0[ok_l] + t_l * dx[ok_l]) ** 2 + (y0[ok_l] + t_l * dy[ok_l]) ** 2
        zl = z0[ok_l] + t_l * dz[ok_l]
        c_val = 1.0 / R
        rad_arg = 1.0 - K1 * (c_val * c_val) * rl2
        valid_b = (rad_arg >= 0.0) & (t_l > -1e-6)
        if np.any(valid_b):
            sag_ref = (c_val * rl2[valid_b]) / (1.0 + np.sqrt(rad_arg[valid_b]))
            match = np.abs(zl[valid_b] - sag_ref) < 1e-5
            inds = np.where(ok_l)[0][valid_b][match]
            t_chosen[inds] = t_l[valid_b][match]

    is_quad = (~is_lin) & (disc >= 0.0)
    if np.any(is_quad):
        sq = np.sqrt(np.maximum(0.0, disc[is_quad]))
        Aq = A[is_quad]
        Bq = B[is_quad]
        t1 = (-Bq - sq) / (2.0 * Aq)
        t2 = (-Bq + sq) / (2.0 * Aq)

        c_val = 1.0 / R
        x0q, y0q, z0q = x0[is_quad], y0[is_quad], z0[is_quad]
        dxq, dyq, dzq = dx[is_quad], dy[is_quad], dz[is_quad]

        def check_branch(tv):
            r2 = (x0q + tv * dxq) ** 2 + (y0q + tv * dyq) ** 2
            zv = z0q + tv * dzq
            rad_arg = 1.0 - K1 * (c_val * c_val) * r2
            ok_rad = (rad_arg >= 0.0) & (tv > -1e-6)
            sag = np.where(ok_rad, (c_val * r2) / (1.0 + np.sqrt(np.maximum(0.0, rad_arg))), np.nan)
            return ok_rad & (np.abs(zv - sag) < 1e-5)

        b1 = check_branch(t1)
        b2 = check_branch(t2)
        t_sel = np.where(b1 & b2, np.minimum(t1, t2), np.where(b1, t1, np.where(b2, t2, np.nan)))
        t_chosen[is_quad] = t_sel

    ok = np.isfinite(t_chosen)
    idx_ok = idx[ok]
    t_ok = t_chosen[ok]
    P_hit_ok = out.P[idx_ok] + t_ok[:, None] * out.D[idx_ok]
    r2_ok = (P_hit_ok[:, 0] - cx) ** 2 + (P_hit_ok[:, 1] - cy) ** 2
    in_ap_ok = r2_ok <= aperture_radius ** 2 + 1e-12

    keep_mask = np.zeros(len(out.P), dtype=bool)
    keep_mask[idx_ok[in_ap_ok]] = True
    out.clip_count += int(np.sum(out.valid & (~keep_mask)))
    out.valid &= keep_mask
    out.P[idx_ok[in_ap_ok]] = P_hit_ok[in_ap_ok]

    # Exact gradient normal of F(x,y,z) = (x-cx)^2 + (y-cy)^2 + K1*(z-zv)^2 - 2*R*(z-zv) = 0:
    # grad F = (2*(x-cx), 2*(y-cy), 2*K1*(z-zv) - 2*R)
    N_surf = np.zeros_like(out.P)
    active = np.where(out.valid)[0]
    if len(active) > 0:
        xa = out.P[active, 0] - cx
        ya = out.P[active, 1] - cy
        za = out.P[active, 2] - z_vertex
        n_vec = np.column_stack([xa, ya, K1 * za - R])
        n_vec /= np.linalg.norm(n_vec, axis=1, keepdims=True)
        N_surf[active] = n_vec

    D_out, new_valid, fT, n_tir = snell_refract(out.D, N_surf, n1, n2, out.valid)
    out.D = D_out
    out.valid = new_valid
    out.weight *= fT
    out.tir_count += n_tir
    return out


# ---------------------------------------------------------------------------
# Exact 3D Tapered / Straight Rectangular Baffle Frustum Clipping
# ---------------------------------------------------------------------------
def clip_frustum_baffle(
    rays: RayBatch,
    z0: float,
    z1: float,
    center0: Tuple[float, float],
    half_xy0: Tuple[float, float],
    center1: Tuple[float, float],
    half_xy1: Tuple[float, float],
) -> RayBatch:
    """
    Clip rays against a 3D rectangular frustum tunnel running from z0 to z1.
    At z = z0: x in [cx0 - hx0, cx0 + hx0], y in [cy0 - hy0, cy0 + hy0]
    At z = z1: x in [cx1 - hx1, cx1 + hx1], y in [cy1 - hy1, cy1 + hy1]
    Because the tunnel is convex and rays are straight lines, a ray stays strictly
    inside the frustum across [z0, z1] iff its points at z = z0 AND z = z1 are both
    inside the respective rectangles! (Mathematically exact for any convex polyhedron
    bounded by z = z0 and z = z1!)
    """
    out = rays.copy()
    idx = np.where(out.valid)[0]
    if len(idx) == 0:
        return out

    P_sub = out.P[idx]
    D_sub = out.D[idx]
    dz = D_sub[:, 2]
    ok_dz = np.abs(dz) > 1e-12

    keep = np.zeros(len(idx), dtype=bool)
    if np.any(ok_dz):
        P_ok = P_sub[ok_dz]
        D_ok = D_sub[ok_dz]
        dz_ok = dz[ok_dz]

        t0 = (z0 - P_ok[:, 2]) / dz_ok
        t1 = (z1 - P_ok[:, 2]) / dz_ok

        x0 = P_ok[:, 0] + t0 * D_ok[:, 0]
        y0 = P_ok[:, 1] + t0 * D_ok[:, 1]
        x1 = P_ok[:, 0] + t1 * D_ok[:, 0]
        y1 = P_ok[:, 1] + t1 * D_ok[:, 1]

        in0 = (np.abs(x0 - center0[0]) <= half_xy0[0] + 1e-9) & (np.abs(y0 - center0[1]) <= half_xy0[1] + 1e-9)
        in1 = (np.abs(x1 - center1[0]) <= half_xy1[0] + 1e-9) & (np.abs(y1 - center1[1]) <= half_xy1[1] + 1e-9)
        keep[ok_dz] = in0 & in1

    lost_idx = idx[~keep]
    out.valid[lost_idx] = False
    out.clip_count += int(len(lost_idx))
    return out


def clip_circular_aperture(
    rays: RayBatch,
    z_ap: float,
    radius: float,
    center_xy: Tuple[float, float] = (0.0, 0.0),
) -> RayBatch:
    """Clip rays against a circular aperture at z = z_ap without advancing ray origin."""
    out = rays.copy()
    idx = np.where(out.valid)[0]
    if len(idx) == 0:
        return out
    dz = out.D[idx, 2]
    ok = np.abs(dz) > 1e-12
    keep = np.zeros(len(idx), dtype=bool)
    if np.any(ok):
        t = (z_ap - out.P[idx[ok], 2]) / dz[ok]
        x = out.P[idx[ok], 0] + t * out.D[idx[ok], 0]
        y = out.P[idx[ok], 1] + t * out.D[idx[ok], 1]
        r2 = (x - center_xy[0]) ** 2 + (y - center_xy[1]) ** 2
        keep[ok] = r2 <= radius ** 2 + 1e-9
    out.valid[idx[~keep]] = False
    out.clip_count += int(np.sum(~keep))
    return out


# ---------------------------------------------------------------------------
# Real Thick Lens Prescription & Builder
# ---------------------------------------------------------------------------
@dataclass
class ThickLens:
    """Real symmetric or asymmetric spherical thick lens."""
    name: str
    material: str
    diameter: float         # outer mechanical diameter [mm]
    clear_aperture: float   # optical clear aperture diameter [mm]
    R1: float               # front surface radius [mm] (>0 convex toward -Z)
    R2: float               # rear surface radius [mm] (<0 convex toward +Z)
    CT: float               # center thickness [mm]
    z_front: float          # Z of front vertex [mm]
    center_xy: Tuple[float, float] = (0.0, 0.0)
    k1: float = 0.0         # front surface conic constant (0 = sphere)
    k2: float = 0.0         # rear surface conic constant (0 = sphere)

    @property
    def z_back(self) -> float:
        return self.z_front + self.CT

    @staticmethod
    def _conic_sag(r: float, R: float, k: float) -> float:
        if np.isinf(R) or abs(R) > 1e8:
            return 0.0
        c = 1.0 / R
        arg = max(0.0, 1.0 - (1.0 + k) * c * c * r * r)
        return (c * r * r) / (1.0 + np.sqrt(arg))

    @property
    def edge_thickness(self) -> float:
        r = self.diameter / 2.0
        sag1 = self._conic_sag(r, self.R1, self.k1)
        sag2 = self._conic_sag(r, self.R2, self.k2)
        return self.CT - sag1 + sag2

    def paraxial_properties(self, band: str = "d") -> dict:
        """Exact thick-lens paraxial EFL, BFL, FFL, H1, H2 (relative to air index)."""
        n = get_index(self.material, band) / get_index("AIR", band)
        inv_R1 = 0.0 if np.isinf(self.R1) else 1.0 / self.R1
        inv_R2 = 0.0 if np.isinf(self.R2) else 1.0 / self.R2
        phi1 = (n - 1.0) * inv_R1
        phi2 = -(n - 1.0) * inv_R2
        phi = phi1 + phi2 - (self.CT / n) * phi1 * phi2
        efl = 1.0 / phi
        # Principal plane offsets from respective vertices
        # H1 relative to front vertex (+ toward +Z)
        h1_rel = (self.CT / n) * (phi2 / phi)
        # H2 relative to back vertex (- toward -Z)
        h2_rel = -(self.CT / n) * (phi1 / phi)
        z_H1 = self.z_front + h1_rel
        z_H2 = self.z_back + h2_rel
        bfl = efl + h2_rel
        ffl = efl - h1_rel
        return {
            "n": n,
            "efl": efl,
            "bfl": bfl,
            "ffl": ffl,
            "z_H1": z_H1,
            "z_H2": z_H2,
            "z_front": self.z_front,
            "z_back": self.z_back,
            "edge_thickness": self.edge_thickness,
        }

    def trace(self, rays: RayBatch, band: str = "d") -> RayBatch:
        """Trace rays sequentially through front and back spherical/conic surfaces."""
        n_air = get_index("AIR", band)
        n_glass = get_index(self.material, band)
        r_ap = self.clear_aperture / 2.0
        r1 = refract_conic_surface(rays, self.z_front, self.R1, self.k1, r_ap, n_air, n_glass, self.center_xy)
        r2 = refract_conic_surface(r1, self.z_back, self.R2, self.k2, r_ap, n_glass, n_air, self.center_xy)
        return r2


def design_aspheric_biconvex_lens(
    efl_target: float,
    diameter: float,
    material: str = "PMMA",
    k: float = -1.0,
    edge_thickness: float = 2.0,
    z_front: float = 0.0,
    clear_aperture: Optional[float] = None,
    name: str = "AsphericBiconvex",
) -> ThickLens:
    """Solve exact symmetric biconvex conic/aspheric thick lens (R1=+R, R2=-R, k1=k2=k)."""
    from scipy.optimize import brentq

    n = get_index(material, "d") / get_index("AIR", "d")
    r_mech = diameter / 2.0
    if clear_aperture is None:
        clear_aperture = diameter - 1.4

    def efl_residual(R: float) -> float:
        c = 1.0 / R
        arg = 1.0 - (1.0 + k) * c * c * r_mech * r_mech
        if arg <= 0.0:
            return -1e6
        sag = (c * r_mech * r_mech) / (1.0 + np.sqrt(arg))
        CT = edge_thickness + 2.0 * sag
        phi1 = (n - 1.0) / R
        phi = 2.0 * phi1 - (CT / n) * (phi1 * phi1)
        return (1.0 / phi) - efl_target

    R_min = r_mech * np.sqrt(max(0.01, 1.0 + k)) * 1.02 if (1.0 + k) > 0 else 2.0
    R_max = efl_target * 5.0
    R_sol = brentq(efl_residual, R_min, R_max, xtol=1e-9)
    c = 1.0 / R_sol
    sag = (c * r_mech * r_mech) / (1.0 + np.sqrt(1.0 - (1.0 + k) * c * c * r_mech * r_mech))
    CT = edge_thickness + 2.0 * sag
    return ThickLens(
        name=name,
        material=material,
        diameter=diameter,
        clear_aperture=clear_aperture,
        R1=R_sol,
        R2=-R_sol,
        CT=CT,
        z_front=z_front,
        k1=k,
        k2=k,
    )


def design_biconvex_lens(
    efl_target: float,
    diameter: float,
    material: str = "N-BK7",
    edge_thickness: float = 2.0,
    z_front: float = 0.0,
    clear_aperture: Optional[float] = None,
    name: str = "Biconvex",
) -> ThickLens:
    """
    Solve exact symmetric biconvex thick lens (R1 = +R, R2 = -R) with exact EFL and edge thickness.
    """
    from scipy.optimize import brentq

    n = get_index(material, "d") / get_index("AIR", "d")
    r_mech = diameter / 2.0
    if clear_aperture is None:
        clear_aperture = diameter - 1.4  # 0.7mm radial mounting bevel

    def efl_residual(R: float) -> float:
        sag = R - np.sqrt(R * R - r_mech * r_mech)
        CT = edge_thickness + 2.0 * sag
        phi1 = (n - 1.0) / R
        phi = 2.0 * phi1 - (CT / n) * (phi1 * phi1)
        return (1.0 / phi) - efl_target

    R_min = r_mech * 1.02
    R_max = efl_target * 5.0
    if efl_residual(R_min) > 0:
        raise ValueError(
            f"Physically impossible spherical biconvex lens: D={diameter}mm, EFL={efl_target}mm in {material} "
            f"(minimum possible EFL at R={R_min:.2f}mm is {efl_target + efl_residual(R_min):.2f}mm)"
        )
    R_sol = brentq(efl_residual, R_min, R_max, xtol=1e-9)
    sag = R_sol - np.sqrt(R_sol * R_sol - r_mech * r_mech)
    CT = edge_thickness + 2.0 * sag
    return ThickLens(
        name=name,
        material=material,
        diameter=diameter,
        clear_aperture=clear_aperture,
        R1=R_sol,
        R2=-R_sol,
        CT=CT,
        z_front=z_front,
    )


# ---------------------------------------------------------------------------
# Optical Wedge / Prism Facet (Single Cell of a 3x4 Segmented Wedge Plate)
# ---------------------------------------------------------------------------
@dataclass
class WedgeFacet:
    """
    One cell of a thin 3x4 segmented optical wedge plate.
    - Back face (or front face) is flat perpendicular to Z at z_flat.
    - Tilted face passes through (cx, cy, z_tilted_center) with slope vector (sx, sy),
      meaning z(x, y) = z_tilted_center + sx * (x - cx) + sy * (y - cy).
      Surface normal proportional to (-sx, -sy, +1).
    - Mode 'flat_front': flat face at z_front (entrance), tilted face at z_back (exit).
    - Mode 'flat_back': tilted face at z_front (entrance), flat face at z_back (exit).
    """
    material: str
    cx: float
    cy: float
    hx: float           # half-width in X [mm]
    hy: float           # half-height in Y [mm]
    z_front: float      # Z of entrance plane (at cell center) [mm]
    center_thickness: float  # center thickness at (cx, cy) [mm]
    sx: float           # dz/dx of tilted face
    sy: float           # dz/dy of tilted face
    mode: str = "flat_back"  # 'flat_back' (tilted entrance, flat exit) or 'flat_front'

    @property
    def z_back(self) -> float:
        return self.z_front + self.center_thickness

    @property
    def wedge_angle_deg(self) -> float:
        return float(np.degrees(np.arctan(np.hypot(self.sx, self.sy))))

    @property
    def min_thickness(self) -> float:
        return self.center_thickness - abs(self.sx) * self.hx - abs(self.sy) * self.hy

    @property
    def max_thickness(self) -> float:
        return self.center_thickness + abs(self.sx) * self.hx + abs(self.sy) * self.hy

    def trace(self, rays: RayBatch, band: str = "d") -> RayBatch:
        n_air = get_index("AIR", band)
        n_mat = get_index(self.material, band)
        rect = (self.cx - self.hx, self.cx + self.hx, self.cy - self.hy, self.cy + self.hy)

        if self.mode == "flat_back":
            # Entrance: tilted face at z_front; Exit: flat face at z_back
            p1 = np.array([self.cx, self.cy, self.z_front], dtype=np.float64)
            n1_vec = np.array([-self.sx, -self.sy, 1.0], dtype=np.float64)
            r1 = refract_tilted_plane(rays, p1, n1_vec, n_air, n_mat, aperture_rect=rect)
            p2 = np.array([self.cx, self.cy, self.z_back], dtype=np.float64)
            n2_vec = np.array([0.0, 0.0, 1.0], dtype=np.float64)
            r2 = refract_tilted_plane(r1, p2, n2_vec, n_mat, n_air, aperture_rect=rect)
            return r2
        else:
            # Entrance: flat face at z_front; Exit: tilted face at z_back
            p1 = np.array([self.cx, self.cy, self.z_front], dtype=np.float64)
            n1_vec = np.array([0.0, 0.0, 1.0], dtype=np.float64)
            r1 = refract_tilted_plane(rays, p1, n1_vec, n_air, n_mat, aperture_rect=rect)
            p2 = np.array([self.cx, self.cy, self.z_back], dtype=np.float64)
            n2_vec = np.array([-self.sx, -self.sy, 1.0], dtype=np.float64)
            r2 = refract_tilted_plane(r1, p2, n2_vec, n_mat, n_air, aperture_rect=rect)
            return r2


if __name__ == "__main__":
    # Self-test: verify exact EFL of designed thick lens by tracing a paraxial ray
    lens = design_biconvex_lens(efl_target=18.0, diameter=25.0, material="N-BK7", edge_thickness=2.0, z_front=30.0)
    props = lens.paraxial_properties("d")
    rays = RayBatch.create([[0.01, 0.0, 0.0]], [[0.0, 0.0, 1.0]])
    out = lens.trace(rays, "d")
    z_focus = out.P[0, 2] - out.P[0, 0] / (out.D[0, 0] / out.D[0, 2])
    bfl_traced = z_focus - lens.z_back
    efl_traced = -0.01 / (out.D[0, 0] / out.D[0, 2])
    print(f"Lens: R1={lens.R1:.4f}, R2={lens.R2:.4f}, CT={lens.CT:.4f}, ET={lens.edge_thickness:.4f}")
    print(f"Paraxial EFL={props['efl']:.6f} vs Traced EFL={efl_traced:.6f}")
    print(f"Paraxial BFL={props['bfl']:.6f} vs Traced BFL={bfl_traced:.6f}")
    assert abs(props["efl"] - efl_traced) < 1e-4, "EFL mismatch!"
    assert abs(props["bfl"] - bfl_traced) < 1e-4, "BFL mismatch!"
    print("SELF-TEST PASSED!")
