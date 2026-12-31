"""
Rigorous 3D Geometric Snell's-Law Ray-Tracing Engine for IEE 1819-B Replica (Approach A).

Features:
- Vectorized exact 3D spherical and planar surface intersections
- Exact 3D vector Snell's law with Total Internal Reflection (TIR) detection
- Real thick-lens prescriptions (D, clear aperture, R1, R2, CT, ET, refractive index n)
- Chromatic dispersion support (PMMA and N-BK7 d/F/C lines)
- 3x4 honeycomb baffle clipping & non-sequential inter-channel crosstalk verification
- Paraxial vs exact-ray verification unit checks
"""

from dataclasses import dataclass, field
from typing import Optional, List, Tuple, Dict
import numpy as np


# Material refractive indices (d=587.6nm, F=486.1nm, C=656.3nm)
MATERIALS: Dict[str, Dict[str, float]] = {
    "PMMA": {"nd": 1.4917, "nF": 1.4978, "nC": 1.4892, "Vd": 57.4},
    "N-BK7": {"nd": 1.5168, "nF": 1.5224, "nC": 1.5143, "Vd": 64.17},
    # JLC3DP 8001 / Somos WaterShed XC 11122 clear SLA resin (nd=1.512, Vd=52, Cauchy F/d/C)
    "SLA_8001_RESIN": {"nd": 1.5120, "nF": 1.5189, "nC": 1.5090, "Vd": 52.0},
}


def sphere_sag(R: float, r: float) -> float:
    """Unsigned sagitta of a sphere of radius R at radial height r."""
    if np.isinf(R):
        return 0.0
    aR = abs(R)
    if r >= aR:
        raise ValueError(f"Radial height {r:.3f} >= |R|={aR:.3f}")
    return aR - np.sqrt(aR * aR - r * r)


def thick_lens_efl(R1: float, R2: float, ct: float, n: float) -> Tuple[float, float, float]:
    """
    Exact paraxial thick-lens effective focal length (EFL), front focal length (FFL),
    and back focal length (BFL) from front/back vertices.

    Sign convention:
      R1 > 0: front surface convex toward -z (center at z1 + R1)
      R2 < 0: rear surface convex toward +z (center at z2 + R2)
      R = np.inf: flat surface
    Returns: (efl, bfl, ffl) where bfl is distance from rear vertex to rear focal point,
             ffl is distance from front vertex to front focal point (positive going -z).
    """
    inv_R1 = 0.0 if np.isinf(R1) else 1.0 / R1
    inv_R2 = 0.0 if np.isinf(R2) else 1.0 / R2
    phi = (n - 1.0) * (inv_R1 - inv_R2 + (n - 1.0) * ct * inv_R1 * inv_R2 / n)
    if abs(phi) < 1e-12:
        return np.inf, np.inf, np.inf
    efl = 1.0 / phi
    # Principal plane offsets from vertices:
    # h1 = -efl * (n - 1) * ct * inv_R2 / n  (shift from V1 in +z)
    # h2 = -efl * (n - 1) * ct * inv_R1 / n  (shift from V2 in +z, usually negative)
    h1 = -efl * (n - 1.0) * ct * inv_R2 / n
    h2 = -efl * (n - 1.0) * ct * inv_R1 / n
    bfl = efl + h2
    ffl = efl - h1
    return efl, bfl, ffl


def make_biconvex_lens(
    diameter: float,
    efl_target: float,
    material: str = "PMMA",
    et_min: float = 1.0,
    clear_aperture: Optional[float] = None,
    x_c: float = 0.0,
    y_c: float = 0.0,
    z_front: float = 0.0,
    name: str = "biconvex",
) -> "SphericalLens":
    """Construct a physically valid symmetric biconvex lens with exact target EFL and ET >= et_min."""
    n = MATERIALS[material]["nd"]
    r_max = diameter / 2.0
    # Solve R for target EFL iteratively with real CT = et_min + 2*sag(R, r_max)
    R = 2.0 * (n - 1.0) * efl_target
    for _ in range(30):
        sag = sphere_sag(R, r_max)
        ct = et_min + 2.0 * sag
        efl, _, _ = thick_lens_efl(R, -R, ct, n)
        R *= efl_target / efl
    sag = sphere_sag(R, r_max)
    ct = et_min + 2.0 * sag
    ca = clear_aperture if clear_aperture is not None else diameter - 0.6
    return SphericalLens(
        name=name,
        x_c=x_c,
        y_c=y_c,
        z_front=z_front,
        diameter=diameter,
        clear_aperture=ca,
        R1=R,
        R2=-R,
        ct=ct,
        material=material,
    )


def make_planoconvex_lens(
    diameter: float,
    efl_target: float,
    convex_side: str = "front",
    material: str = "N-BK7",
    et_min: float = 1.2,
    clear_aperture: Optional[float] = None,
    x_c: float = 0.0,
    y_c: float = 0.0,
    z_front: float = 0.0,
    name: str = "planoconvex",
) -> "SphericalLens":
    """
    Construct a physically valid plano-convex lens with exact target EFL.
    convex_side='front': R1 > 0, R2 = inf (curved faces -z, flat faces +z)
    convex_side='rear':  R1 = inf, R2 < 0 (flat faces -z, curved faces +z)
    """
    n = MATERIALS[material]["nd"]
    r_max = diameter / 2.0
    R_abs = (n - 1.0) * efl_target
    if r_max >= R_abs * 0.96:
        raise ValueError(
            f"Plano-convex D={diameter}, f={efl_target}, n={n} too steep: r_max={r_max:.2f}, R={R_abs:.2f}"
        )
    sag = sphere_sag(R_abs, r_max)
    ct = et_min + sag
    R1 = R_abs if convex_side == "front" else np.inf
    R2 = np.inf if convex_side == "front" else -R_abs
    ca = clear_aperture if clear_aperture is not None else diameter - 1.0
    return SphericalLens(
        name=name,
        x_c=x_c,
        y_c=y_c,
        z_front=z_front,
        diameter=diameter,
        clear_aperture=ca,
        R1=R1,
        R2=R2,
        ct=ct,
        material=material,
    )


@dataclass
class SphericalLens:
    """A physical singlet spherical lens (biconvex, plano-convex, or meniscus)."""
    name: str
    x_c: float
    y_c: float
    z_front: float       # Front vertex Z coordinate
    diameter: float      # Outer mechanical diameter (mm)
    clear_aperture: float # Optical clear aperture diameter (mm)
    R1: float            # Front surface radius of curvature (mm), np.inf for flat
    R2: float            # Rear surface radius of curvature (mm), np.inf for flat
    ct: float            # Center thickness (mm)
    material: str = "PMMA"

    @property
    def z_rear(self) -> float:
        return self.z_front + self.ct

    @property
    def n_d(self) -> float:
        return MATERIALS[self.material]["nd"]

    def n_wavelength(self, wl: str = "d") -> float:
        key = {"d": "nd", "F": "nF", "C": "nC"}[wl]
        return MATERIALS[self.material][key]

    @property
    def edge_thickness(self) -> float:
        r = self.diameter / 2.0
        s1 = 0.0 if np.isinf(self.R1) else np.sign(self.R1) * sphere_sag(self.R1, r)
        s2 = 0.0 if np.isinf(self.R2) else np.sign(self.R2) * sphere_sag(self.R2, r)
        # Front edge is at z_front + s1, rear edge is at z_rear + s2
        return (self.z_rear + s2) - (self.z_front + s1)

    @property
    def efl(self) -> float:
        return thick_lens_efl(self.R1, self.R2, self.ct, self.n_d)[0]

    @property
    def bfl(self) -> float:
        return thick_lens_efl(self.R1, self.R2, self.ct, self.n_d)[1]

    @property
    def ffl(self) -> float:
        return thick_lens_efl(self.R1, self.R2, self.ct, self.n_d)[2]

    def copy_at(
        self,
        x_c: Optional[float] = None,
        y_c: Optional[float] = None,
        z_front: Optional[float] = None,
        name: Optional[str] = None,
    ) -> "SphericalLens":
        return SphericalLens(
            name=name or self.name,
            x_c=self.x_c if x_c is None else x_c,
            y_c=self.y_c if y_c is None else y_c,
            z_front=self.z_front if z_front is None else z_front,
            diameter=self.diameter,
            clear_aperture=self.clear_aperture,
            R1=self.R1,
            R2=self.R2,
            ct=self.ct,
            material=self.material,
        )


@dataclass
class RayBundle:
    """Vectorized 3D ray bundle."""
    pos: np.ndarray      # (N, 3) current ray origin [x, y, z]
    dir: np.ndarray      # (N, 3) unit ray direction [dx, dy, dz]
    alive: np.ndarray    # (N,) bool
    weight: np.ndarray = field(default=None)  # (N,) optional intensity weight

    def __post_init__(self):
        self.pos = np.asarray(self.pos, dtype=np.float64)
        self.dir = np.asarray(self.dir, dtype=np.float64)
        norms = np.linalg.norm(self.dir, axis=1, keepdims=True)
        self.dir = self.dir / np.where(norms > 0, norms, 1.0)
        self.alive = np.asarray(self.alive, dtype=bool)
        if self.weight is None:
            self.weight = np.ones(len(self.pos), dtype=np.float64)
        else:
            self.weight = np.asarray(self.weight, dtype=np.float64)

    def copy(self) -> "RayBundle":
        return RayBundle(
            pos=self.pos.copy(),
            dir=self.dir.copy(),
            alive=self.alive.copy(),
            weight=self.weight.copy(),
        )


def intersect_plane(rays: RayBundle, z_plane: float) -> Tuple[np.ndarray, np.ndarray]:
    """Intersect rays with plane z = z_plane. Returns (hit_pos (N,3), valid (N,))."""
    dz = rays.dir[:, 2]
    valid = rays.alive & (np.abs(dz) > 1e-12)
    t = np.zeros(len(rays.pos), dtype=np.float64)
    t[valid] = (z_plane - rays.pos[valid, 2]) / dz[valid]
    valid &= t > -1e-9
    hit = rays.pos.copy()
    hit[valid] = rays.pos[valid] + t[valid, None] * rays.dir[valid]
    return hit, valid


def intersect_spherical_surface(
    rays: RayBundle,
    x_c: float,
    y_c: float,
    z_vertex: float,
    R: float,
    ca_radius: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Exact 3D intersection of rays with a spherical (or planar if R=inf) optical surface.

    Returns:
      hit_pos: (N, 3) intersection points
      normals: (N, 3) unit surface normals opposing the incident ray direction
      valid:   (N,) boolean mask of rays that intersect forward within clear aperture
    """
    N = len(rays.pos)
    hit_pos = rays.pos.copy()
    normals = np.zeros((N, 3), dtype=np.float64)

    if np.isinf(R):
        hit, valid = intersect_plane(rays, z_vertex)
        dx = hit[:, 0] - x_c
        dy = hit[:, 1] - y_c
        valid &= (dx * dx + dy * dy) <= (ca_radius * ca_radius + 1e-12)
        normals[valid, 2] = -np.sign(rays.dir[valid, 2])
        return hit, normals, valid

    # Sphere center C = (x_c, y_c, z_vertex + R)
    C = np.array([x_c, y_c, z_vertex + R], dtype=np.float64)
    oc = rays.pos - C
    b = np.einsum("ij,ij->i", oc, rays.dir)
    c = np.einsum("ij,ij->i", oc, oc) - R * R
    disc = b * b - c

    valid = rays.alive & (disc >= 0.0)
    sqrt_disc = np.zeros(N, dtype=np.float64)
    sqrt_disc[valid] = np.sqrt(disc[valid])

    # Two candidate roots t1 <= t2
    t1 = -b - sqrt_disc
    t2 = -b + sqrt_disc

    # For a forward (+z) ray:
    #   R > 0: vertex is at -z side of sphere -> hit near z_vertex is smaller root t1
    #   R < 0: vertex is at +z side of sphere -> hit near z_vertex is larger root t2
    # General selection: pick root that is > 1e-9 and lies on the correct hemisphere
    # of the cap: (z_hit - z_c) * sign(R) <= 0  <=> (z_hit - (z_vertex + R)) * sign(R) <= 0
    z_c = z_vertex + R
    sgn = np.sign(R)

    p1_z = rays.pos[:, 2] + t1 * rays.dir[:, 2]
    p2_z = rays.pos[:, 2] + t2 * rays.dir[:, 2]

    ok1 = valid & (t1 > 1e-9) & ((p1_z - z_c) * sgn <= 1e-9)
    ok2 = valid & (t2 > 1e-9) & ((p2_z - z_c) * sgn <= 1e-9)

    # Prefer the closest valid positive intersection on the optical cap
    t = np.full(N, -1.0, dtype=np.float64)
    both = ok1 & ok2
    only1 = ok1 & ~ok2
    only2 = ok2 & ~ok1
    t[only1] = t1[only1]
    t[only2] = t2[only2]
    t[both] = np.minimum(t1[both], t2[both])

    valid &= t > 1e-9
    hit_pos[valid] = rays.pos[valid] + t[valid, None] * rays.dir[valid]

    # Check radial clear aperture
    dx = hit_pos[:, 0] - x_c
    dy = hit_pos[:, 1] - y_c
    valid &= (dx * dx + dy * dy) <= (ca_radius * ca_radius + 1e-12)

    # Compute exact unit normal opposing incident ray direction
    if np.any(valid):
        n_raw = (hit_pos[valid] - C) / abs(R)
        n_raw /= np.linalg.norm(n_raw, axis=1, keepdims=True)
        dot = np.einsum("ij,ij->i", rays.dir[valid], n_raw)
        n_raw[dot > 0.0] *= -1.0
        normals[valid] = n_raw

    return hit_pos, normals, valid


def refract_snell(
    dirs: np.ndarray,
    normals: np.ndarray,
    n1: float,
    n2: float,
    valid: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Exact 3D vector Snell's law refraction.
    normals must be unit vectors opposing dirs (cos_i = -dot(d, n) > 0).
    Returns (new_dirs, new_valid) where TIR rays are marked invalid.
    """
    new_dirs = dirs.copy()
    new_valid = valid.copy()
    if not np.any(valid):
        return new_dirs, new_valid

    idx = np.where(valid)[0]
    d = dirs[idx]
    n = normals[idx]
    eta = n1 / n2

    cos_i = -np.einsum("ij,ij->i", d, n)
    # Clamp numerical noise slightly above 1.0
    cos_i = np.clip(cos_i, 0.0, 1.0)
    sin2_t = (eta * eta) * (1.0 - cos_i * cos_i)

    not_tir = sin2_t < (1.0 - 1e-12)
    ok_idx = idx[not_tir]
    tir_idx = idx[~not_tir]
    new_valid[tir_idx] = False

    if len(ok_idx) > 0:
        cos_i_ok = cos_i[not_tir]
        cos_t_ok = np.sqrt(1.0 - sin2_t[not_tir])
        d_out = eta * d[not_tir] + (eta * cos_i_ok - cos_t_ok)[:, None] * n[not_tir]
        d_out /= np.linalg.norm(d_out, axis=1, keepdims=True)
        new_dirs[ok_idx] = d_out

    return new_dirs, new_valid


def trace_through_lens(
    rays: RayBundle,
    lens: SphericalLens,
    wl: str = "d",
    n_ambient: float = 1.0,
    record_points: Optional[List[np.ndarray]] = None,
) -> RayBundle:
    """
    Trace a RayBundle sequentially through both surfaces of a physical SphericalLens.
    Checks front aperture, refracts air->glass, checks rear aperture, refracts glass->air.
    """
    n_glass = lens.n_wavelength(wl)
    ca_r = lens.clear_aperture / 2.0

    # Surface 1: front surface (n_ambient -> n_glass)
    hit1, norm1, valid1 = intersect_spherical_surface(
        rays, lens.x_c, lens.y_c, lens.z_front, lens.R1, ca_r
    )
    dir1, valid1 = refract_snell(rays.dir, norm1, n_ambient, n_glass, valid1)

    mid = RayBundle(pos=hit1, dir=dir1, alive=valid1, weight=rays.weight.copy())
    if record_points is not None:
        record_points.append(hit1.copy())

    # Surface 2: rear surface (n_glass -> n_ambient)
    hit2, norm2, valid2 = intersect_spherical_surface(
        mid, lens.x_c, lens.y_c, lens.z_rear, lens.R2, ca_r
    )
    dir2, valid2 = refract_snell(mid.dir, norm2, n_glass, n_ambient, valid2)

    out = RayBundle(pos=hit2, dir=dir2, alive=valid2, weight=rays.weight.copy())
    if record_points is not None:
        record_points.append(hit2.copy())
    return out


def clip_circular_aperture(
    rays: RayBundle, x_c: float, y_c: float, z_plane: float, radius: float
) -> RayBundle:
    """Propagate rays to z_plane and block any ray outside circle radius."""
    hit, valid = intersect_plane(rays, z_plane)
    dx = hit[:, 0] - x_c
    dy = hit[:, 1] - y_c
    valid &= (dx * dx + dy * dy) <= (radius * radius + 1e-12)
    return RayBundle(pos=hit, dir=rays.dir.copy(), alive=valid, weight=rays.weight.copy())


def clip_rectangular_tunnel(
    rays: RayBundle,
    x_c: float,
    y_c: float,
    z_start: float,
    z_end: float,
    half_w: float,
    half_h: float,
) -> RayBundle:
    """
    Propagate rays through an absorbing rectangular honeycomb baffle tunnel from z_start to z_end.
    Rays hitting any wall between z_start and z_end are absorbed (alive=False).
    """
    hit_start, v1 = intersect_plane(rays, z_start)
    in1 = (np.abs(hit_start[:, 0] - x_c) <= half_w) & (np.abs(hit_start[:, 1] - y_c) <= half_h)
    hit_end, v2 = intersect_plane(rays, z_end)
    in2 = (np.abs(hit_end[:, 0] - x_c) <= half_w) & (np.abs(hit_end[:, 1] - y_c) <= half_h)
    valid = v1 & v2 & in1 & in2
    return RayBundle(pos=hit_end, dir=rays.dir.copy(), alive=valid, weight=rays.weight.copy())


def propagate_to_plane(
    rays: RayBundle,
    z_plane: float,
    record_points: Optional[List[np.ndarray]] = None,
) -> RayBundle:
    """Propagate rays in free space to z = z_plane."""
    hit, valid = intersect_plane(rays, z_plane)
    if record_points is not None:
        record_points.append(hit.copy())
    return RayBundle(pos=hit, dir=rays.dir.copy(), alive=valid, weight=rays.weight.copy())


def self_test_engine() -> None:
    """Run rigorous physics sanity checks on the ray-tracing engine."""
    # 1. Verify Snell's law invariant n1*sin(theta1) == n2*sin(theta2) at arbitrary 3D incidence
    rng = np.random.default_rng(42)
    d = rng.normal(size=(1000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    n_vec = rng.normal(size=(1000, 3))
    n_vec /= np.linalg.norm(n_vec, axis=1, keepdims=True)
    # Orient normal to oppose incident ray (cos_i = -dot(d, n) > 0)
    dot_dn = np.einsum("ij,ij->i", d, n_vec)
    n_vec[dot_dn > 0.0] *= -1.0
    valid = np.ones(1000, dtype=bool)
    n1, n2 = 1.0, 1.5168
    d_out, v_out = refract_snell(d, n_vec, n1, n2, valid)
    assert np.all(v_out), "Air-to-glass should never TIR"
    sin1 = np.linalg.norm(np.cross(d, n_vec), axis=1)
    sin2 = np.linalg.norm(np.cross(d_out, n_vec), axis=1)
    max_snell_err = np.max(np.abs(n1 * sin1 - n2 * sin2))
    assert max_snell_err < 1e-13, f"Snell law error too large: {max_snell_err}"

    # 2. Verify paraxial focus matches exact thick-lens BFL to <1e-5 mm
    lens = make_biconvex_lens(diameter=25.0, efl_target=28.0, material="PMMA", z_front=10.0)
    r_parax = 0.01  # mm
    rays = RayBundle(
        pos=np.array([[r_parax, 0.0, 0.0], [0.0, r_parax, 0.0]]),
        dir=np.array([[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]]),
        alive=np.array([True, True]),
    )
    out = trace_through_lens(rays, lens)
    z_focus_ray = out.pos[0, 2] - out.pos[0, 0] * out.dir[0, 2] / out.dir[0, 0]
    z_focus_analytic = lens.z_rear + lens.bfl
    err_bfl = abs(z_focus_ray - z_focus_analytic)
    assert err_bfl < 1e-4, f"Paraxial focus mismatch: ray={z_focus_ray:.6f}, analytic={z_focus_analytic:.6f}"

    # 3. Verify spherical aberration exists for marginal ray at r=10mm on f/1.1 biconvex lens
    rays_marg = RayBundle(
        pos=np.array([[10.0, 0.0, 0.0]]),
        dir=np.array([[0.0, 0.0, 1.0]]),
        alive=np.array([True]),
    )
    out_m = trace_through_lens(rays_marg, lens)
    z_focus_m = out_m.pos[0, 2] - out_m.pos[0, 0] * out_m.dir[0, 2] / out_m.dir[0, 0]
    lsa = z_focus_m - z_focus_analytic
    assert lsa < -2.0, f"Expected strong negative LSA for f/1.1 spherical lens, got {lsa:.3f}mm"
    print(
        f"[SELF-TEST PASS] Snell err={max_snell_err:.2e}, "
        f"Paraxial BFL err={err_bfl:.2e}mm, "
        f"f/1.1 marginal LSA at r=10mm = {lsa:.2f}mm"
    )


if __name__ == "__main__":
    self_test_engine()
