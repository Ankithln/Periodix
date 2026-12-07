"""Validated dataset of all 118 chemical elements based on IUPAC & NIST reference values.

Notes on scientific integrity:
- Values that are not experimentally established (such as Pauling electronegativity for
  He, Ne, Ar, and transactinide elements 104-118, or bulk STP phase for short-lived
  synthetic elements 101-118) are stored explicitly as None / "Unknown" rather than fabricated.
- Elements with no stable isotopes use the mass number of their longest-lived isotope
  with `mass_is_most_stable_isotope=True`.
"""

from typing import Literal
from pydantic import BaseModel, Field, model_validator

ElementCategory = Literal[
    "alkali-metal",
    "alkaline-earth-metal",
    "transition-metal",
    "post-transition-metal",
    "metalloid",
    "reactive-nonmetal",
    "noble-gas",
    "lanthanide",
    "actinide",
    "unknown",
]

PhysicalState = Literal["Gas", "Liquid", "Solid", "Unknown"]
OrbitalBlock = Literal["s", "p", "d", "f"]


class ElementRecord(BaseModel):
    """Schema-validated chemical element record."""

    atomic_number: int = Field(..., ge=1, le=118)
    symbol: str = Field(..., min_length=1, max_length=3)
    name: str = Field(..., min_length=2, max_length=40)
    atomic_mass: float = Field(..., gt=0)
    mass_is_most_stable_isotope: bool = False
    category: ElementCategory
    group: int | None = Field(default=None, ge=1, le=18)
    period: int = Field(..., ge=1, le=7)
    block: OrbitalBlock
    grid_row: int = Field(..., ge=1, le=10)
    grid_col: int = Field(..., ge=1, le=18)
    electron_configuration: str = Field(..., min_length=2)
    electronegativity: float | None = Field(default=None, ge=0.5, le=4.5)
    physical_state: PhysicalState
    atomic_radius_pm: float | None = Field(default=None, gt=0)
    ionization_energy_ev: float | None = Field(default=None, gt=0)
    discovered_year: int | None = None
    summary: str = Field(..., min_length=10)

    @model_validator(mode="after")
    def validate_block_and_grid(self) -> "ElementRecord":
        if self.block == "f" and self.group is not None:
            raise ValueError(f"f-block element {self.symbol} must have group=None")
        if self.block != "f" and self.group is None:
            raise ValueError(f"Non-f-block element {self.symbol} must define group 1..18")
        return self


def _e(
    z: int,
    symbol: str,
    name: str,
    mass: float,
    category: ElementCategory,
    group: int | None,
    period: int,
    block: OrbitalBlock,
    grid_row: int,
    grid_col: int,
    econfig: str,
    eneg: float | None,
    state: PhysicalState,
    radius_pm: float | None,
    ie_ev: float | None,
    year: int | None,
    summary: str,
    isotope_mass: bool = False,
) -> dict:
    return {
        "atomic_number": z,
        "symbol": symbol,
        "name": name,
        "atomic_mass": mass,
        "mass_is_most_stable_isotope": isotope_mass,
        "category": category,
        "group": group,
        "period": period,
        "block": block,
        "grid_row": grid_row,
        "grid_col": grid_col,
        "electron_configuration": econfig,
        "electronegativity": eneg,
        "physical_state": state,
        "atomic_radius_pm": radius_pm,
        "ionization_energy_ev": ie_ev,
        "discovered_year": year,
        "summary": summary,
    }


RAW_ELEMENTS: list[dict] = [
    # Period 1
    _e(1, "H", "Hydrogen", 1.008, "reactive-nonmetal", 1, 1, "s", 1, 1, "1s1", 2.20, "Gas", 53, 13.598, 1766, "Lightest chemical element and the most abundant substance in the universe, forming covalent and ionic hydrides."),
    _e(2, "He", "Helium", 4.0026, "noble-gas", 18, 1, "s", 1, 18, "1s2", None, "Gas", 31, 24.587, 1868, "Colorless, inert monatomic noble gas with the highest first ionization energy of any element."),

    # Period 2
    _e(3, "Li", "Lithium", 6.94, "alkali-metal", 1, 2, "s", 2, 1, "[He] 2s1", 0.98, "Solid", 167, 5.392, 1817, "Lightest solid metal at standard conditions, highly reactive with water and central to high-density electrochemical cells."),
    _e(4, "Be", "Beryllium", 9.0122, "alkaline-earth-metal", 2, 2, "s", 2, 2, "[He] 2s2", 1.57, "Solid", 112, 9.323, 1798, "Stiff, lightweight alkaline earth metal transparent to X-rays and used in aerospace alloys."),
    _e(5, "B", "Boron", 10.81, "metalloid", 13, 2, "p", 2, 13, "[He] 2s2 2p1", 2.04, "Solid", 87, 8.298, 1808, "Electron-deficient metalloid that forms strong covalent networks, borates, and borosilicate glass."),
    _e(6, "C", "Carbon", 12.011, "reactive-nonmetal", 14, 2, "p", 2, 14, "[He] 2s2 2p2", 2.55, "Solid", 67, 11.260, None, "Tetravalent nonmetal capable of catenation into chains and rings, forming the backbone of organic chemistry."),
    _e(7, "N", "Nitrogen", 14.007, "reactive-nonmetal", 15, 2, "p", 2, 15, "[He] 2s2 2p3", 3.04, "Gas", 56, 14.534, 1772, "Diatomic gas making up ~78% of Earth's atmosphere, stabilized by a strong triple covalent bond."),
    _e(8, "O", "Oxygen", 15.999, "reactive-nonmetal", 16, 2, "p", 2, 16, "[He] 2s2 2p4", 3.44, "Gas", 48, 13.618, 1774, "Highly electronegative chalcogen essential for aerobic respiration and most terrestrial oxide minerals."),
    _e(9, "F", "Fluorine", 18.998, "reactive-nonmetal", 17, 2, "p", 2, 17, "[He] 2s2 2p5", 3.98, "Gas", 42, 17.423, 1886, "Most electronegative and chemically reactive halogen, oxidizing almost all other elements."),
    _e(10, "Ne", "Neon", 20.180, "noble-gas", 18, 2, "p", 2, 18, "[He] 2s2 2p6", None, "Gas", 38, 21.565, 1898, "Monatomic noble gas with a closed 2p shell, emitting bright red-orange light in high-voltage discharge tubes."),

    # Period 3
    _e(11, "Na", "Sodium", 22.990, "alkali-metal", 1, 3, "s", 3, 1, "[Ne] 3s1", 0.93, "Solid", 190, 5.139, 1807, "Soft, silvery alkali metal that readily loses its single 3s valence electron to form Na+ ions."),
    _e(12, "Mg", "Magnesium", 24.305, "alkaline-earth-metal", 2, 3, "s", 3, 2, "[Ne] 3s2", 1.31, "Solid", 145, 7.646, 1755, "Lightweight structural alkaline earth metal critical to chlorophyll coordination and cellular ATP reactions."),
    _e(13, "Al", "Aluminum", 26.982, "post-transition-metal", 13, 3, "p", 3, 13, "[Ne] 3s2 3p1", 1.61, "Solid", 118, 5.986, 1825, "Abundant, corrosion-resistant post-transition metal protected by a self-passivating Al2O3 surface film."),
    _e(14, "Si", "Silicon", 28.085, "metalloid", 14, 3, "p", 3, 14, "[Ne] 3s2 3p2", 1.90, "Solid", 111, 8.152, 1824, "Tetravalent semiconductor metalloid forming silicate minerals and modern integrated-circuit wafers."),
    _e(15, "P", "Phosphorus", 30.974, "reactive-nonmetal", 15, 3, "p", 3, 15, "[Ne] 3s2 3p3", 2.19, "Solid", 98, 10.487, 1669, "Multivalent nonmetal exhibiting white, red, and black allotropes, essential to nucleic acids and ATP."),
    _e(16, "S", "Sulfur", 32.06, "reactive-nonmetal", 16, 3, "p", 3, 16, "[Ne] 3s2 3p4", 2.58, "Solid", 88, 10.360, None, "Bright yellow chalcogen forming S8 rings, sulfide ores, and sulfuric acid."),
    _e(17, "Cl", "Chlorine", 35.45, "reactive-nonmetal", 17, 3, "p", 3, 17, "[Ne] 3s2 3p5", 3.16, "Gas", 79, 12.968, 1774, "Yellow-green halogen gas widely used in water disinfection, PVC synthesis, and halide salts."),
    _e(18, "Ar", "Argon", 39.948, "noble-gas", 18, 3, "p", 3, 18, "[Ne] 3s2 3p6", None, "Gas", 71, 15.760, 1894, "Third most abundant gas in Earth's atmosphere (~0.93%), used as an inert shielding atmosphere."),

    # Period 4
    _e(19, "K", "Potassium", 39.098, "alkali-metal", 1, 4, "s", 4, 1, "[Ar] 4s1", 0.82, "Solid", 243, 4.341, 1807, "Highly electropositive alkali metal vital to nerve action potentials and agricultural fertilizers."),
    _e(20, "Ca", "Calcium", 40.078, "alkaline-earth-metal", 2, 4, "s", 4, 2, "[Ar] 4s2", 1.00, "Solid", 194, 6.113, 1808, "Reactive alkaline earth metal forming limestone, bone hydroxyapatite, and cellular signaling ions."),
    _e(21, "Sc", "Scandium", 44.956, "transition-metal", 3, 4, "d", 4, 3, "[Ar] 3d1 4s2", 1.36, "Solid", 184, 6.561, 1879, "First 3d transition metal, used in lightweight aluminum-scandium aerospace alloys."),
    _e(22, "Ti", "Titanium", 47.867, "transition-metal", 4, 4, "d", 4, 4, "[Ar] 3d2 4s2", 1.54, "Solid", 176, 6.828, 1791, "High strength-to-weight transition metal valued for biocompatibility and corrosion resistance."),
    _e(23, "V", "Vanadium", 50.942, "transition-metal", 5, 4, "d", 4, 5, "[Ar] 3d3 4s2", 1.63, "Solid", 171, 6.746, 1801, "Ductile transition metal known for colorful oxidation states (+2 to +5) and high-strength steel alloys."),
    _e(24, "Cr", "Chromium", 51.996, "transition-metal", 6, 4, "d", 4, 6, "[Ar] 3d5 4s1", 1.66, "Solid", 166, 6.767, 1797, "Hard transition metal with a half-filled 3d5 configuration, enabling stainless steel passivation."),
    _e(25, "Mn", "Manganese", 54.938, "transition-metal", 7, 4, "d", 4, 7, "[Ar] 3d5 4s2", 1.55, "Solid", 161, 7.434, 1774, "Transition metal essential for steel desulfurization and oxygen-evolving photosynthesis complexes."),
    _e(26, "Fe", "Iron", 55.845, "transition-metal", 8, 4, "d", 4, 8, "[Ar] 3d6 4s2", 1.83, "Solid", 156, 7.902, None, "Ferromagnetic transition metal forming Earth's core, hemoglobin oxygen carriers, and structural steel."),
    _e(27, "Co", "Cobalt", 58.933, "transition-metal", 9, 4, "d", 4, 9, "[Ar] 3d7 4s2", 1.88, "Solid", 152, 7.881, 1735, "Ferromagnetic metal at the center of vitamin B12 and lithium-ion battery cathodes."),
    _e(28, "Ni", "Nickel", 58.693, "transition-metal", 10, 4, "d", 4, 10, "[Ar] 3d8 4s2", 1.91, "Solid", 149, 7.640, 1751, "Corrosion-resistant transition metal widely used in superalloys, hydrogenation catalysis, and plating."),
    _e(29, "Cu", "Copper", 63.546, "transition-metal", 11, 4, "d", 4, 11, "[Ar] 3d10 4s1", 1.90, "Solid", 145, 7.726, None, "Reddish-gold metal with exceptional electrical and thermal conductivity due to its filled 3d10 shell."),
    _e(30, "Zn", "Zinc", 65.38, "transition-metal", 12, 4, "d", 4, 12, "[Ar] 3d10 4s2", 1.65, "Solid", 142, 9.394, 1746, "Group 12 metal used in galvanizing steel, brass alloys, and metalloenzyme active sites."),
    _e(31, "Ga", "Gallium", 69.723, "post-transition-metal", 13, 4, "p", 4, 13, "[Ar] 3d10 4s2 4p1", 1.81, "Solid", 136, 5.999, 1875, "Low-melting post-transition metal (melts at 29.8 °C) vital to GaAs and GaN semiconductors."),
    _e(32, "Ge", "Germanium", 72.630, "metalloid", 14, 4, "p", 4, 14, "[Ar] 3d10 4s2 4p2", 2.01, "Solid", 125, 7.900, 1886, "Lustrous metalloid semiconductor used in fiber-optic cores and infrared optics."),
    _e(33, "As", "Arsenic", 74.922, "metalloid", 15, 4, "p", 4, 15, "[Ar] 3d10 4s2 4p3", 2.18, "Solid", 114, 9.789, None, "Pnictogen metalloid used in III-V compound semiconductors and lead-acid battery grid alloys."),
    _e(34, "Se", "Selenium", 78.971, "reactive-nonmetal", 16, 4, "p", 4, 16, "[Ar] 3d10 4s2 4p4", 2.55, "Solid", 103, 9.752, 1817, "Photoconductive chalcogen nonmetal needed in trace biological amounts for selenoproteins."),
    _e(35, "Br", "Bromine", 79.904, "reactive-nonmetal", 17, 4, "p", 4, 17, "[Ar] 3d10 4s2 4p5", 2.96, "Liquid", 94, 11.814, 1826, "Only nonmetallic element that is liquid at standard room temperature, forming fuming red-brown vapors."),
    _e(36, "Kr", "Krypton", 83.798, "noble-gas", 18, 4, "p", 4, 18, "[Ar] 3d10 4s2 4p6", 3.00, "Gas", 88, 14.000, 1898, "Heavy noble gas capable of forming compounds with fluorine such as KrF2."),

    # Period 5
    _e(37, "Rb", "Rubidium", 85.468, "alkali-metal", 1, 5, "s", 5, 1, "[Kr] 5s1", 0.82, "Solid", 265, 4.177, 1861, "Very soft alkali metal that ignites spontaneously in air and is used in atomic clocks."),
    _e(38, "Sr", "Strontium", 87.62, "alkaline-earth-metal", 2, 5, "s", 5, 2, "[Kr] 5s2", 0.95, "Solid", 219, 5.695, 1790, "Alkaline earth metal producing bright crimson emission lines used in pyrotechnics and optical glass."),
    _e(39, "Y", "Yttrium", 88.906, "transition-metal", 3, 5, "d", 5, 3, "[Kr] 4d1 5s2", 1.22, "Solid", 212, 6.217, 1794, "Rare-earth transition metal used in YAG lasers, phosphors, and YBCO high-temperature superconductors."),
    _e(40, "Zr", "Zirconium", 91.224, "transition-metal", 4, 5, "d", 5, 4, "[Kr] 4d2 5s2", 1.33, "Solid", 206, 6.634, 1789, "Refractory transition metal with low thermal neutron absorption, used in nuclear fuel cladding."),
    _e(41, "Nb", "Niobium", 92.906, "transition-metal", 5, 5, "d", 5, 5, "[Kr] 4d4 5s1", 1.60, "Solid", 198, 6.759, 1801, "Ductile superconducting metal used in MRI superconducting magnets and particle accelerator cavities."),
    _e(42, "Mo", "Molybdenum", 95.95, "transition-metal", 6, 5, "d", 5, 6, "[Kr] 4d5 5s1", 2.16, "Solid", 190, 7.092, 1778, "High-melting transition metal essential to nitrogenase enzymes and high-temperature steel alloys."),
    _e(43, "Tc", "Technetium", 98.0, "transition-metal", 7, 5, "d", 5, 7, "[Kr] 4d5 5s2", 1.90, "Solid", 183, 7.280, 1937, "Lightest element with no stable isotopes; Tc-99m is widely used in medical diagnostic imaging.", isotope_mass=True),
    _e(44, "Ru", "Ruthenium", 101.07, "transition-metal", 8, 5, "d", 5, 8, "[Kr] 4d7 5s1", 2.20, "Solid", 178, 7.361, 1844, "Platinum-group metal used in wear-resistant electrical contacts and olefin metathesis catalysts."),
    _e(45, "Rh", "Rhodium", 102.91, "transition-metal", 9, 5, "d", 5, 9, "[Kr] 4d8 5s1", 2.28, "Solid", 173, 7.459, 1803, "Highly reflective noble transition metal central to automotive three-way catalytic converters."),
    _e(46, "Pd", "Palladium", 106.42, "transition-metal", 10, 5, "d", 5, 10, "[Kr] 4d10", 2.20, "Solid", 169, 8.337, 1803, "Noble metal with an unusual 4d10 ground configuration, capable of absorbing huge volumes of hydrogen."),
    _e(47, "Ag", "Silver", 107.87, "transition-metal", 11, 5, "d", 5, 11, "[Kr] 4d10 5s1", 1.93, "Solid", 165, 7.576, None, "Element with the highest electrical and thermal conductivity of any metal."),
    _e(48, "Cd", "Cadmium", 112.41, "transition-metal", 12, 5, "d", 5, 12, "[Kr] 4d10 5s2", 1.69, "Solid", 161, 8.994, 1817, "Soft bluish-white Group 12 metal used in quantum dots (CdSe) and specialized control rods."),
    _e(49, "In", "Indium", 114.82, "post-transition-metal", 13, 5, "p", 5, 13, "[Kr] 4d10 5s2 5p1", 1.78, "Solid", 156, 5.786, 1863, "Malleable post-transition metal essential for transparent indium tin oxide (ITO) touchscreens."),
    _e(50, "Sn", "Tin", 118.71, "post-transition-metal", 14, 5, "p", 5, 14, "[Kr] 4d10 5s2 5p2", 1.96, "Solid", 145, 7.344, None, "Post-transition metal used in lead-free electronics solder and bronze alloys."),
    _e(51, "Sb", "Antimony", 121.76, "metalloid", 15, 5, "p", 5, 15, "[Kr] 4d10 5s2 5p3", 2.05, "Solid", 133, 8.608, None, "Lustrous metalloid used in flame-retardant formulations and hardened lead alloys."),
    _e(52, "Te", "Tellurium", 127.60, "metalloid", 16, 5, "p", 5, 16, "[Kr] 4d10 5s2 5p4", 2.10, "Solid", 123, 9.010, 1782, "Rare metalloid used in cadmium telluride thin-film solar cells and thermoelectric coolers."),
    _e(53, "I", "Iodine", 126.90, "reactive-nonmetal", 17, 5, "p", 5, 17, "[Kr] 4d10 5s2 5p5", 2.66, "Solid", 115, 10.451, 1811, "Heaviest stable halogen, forming purple vapor upon warming and required for thyroid hormones."),
    _e(54, "Xe", "Xenon", 131.29, "noble-gas", 18, 5, "p", 5, 18, "[Kr] 4d10 5s2 5p6", 2.60, "Gas", 108, 12.130, 1898, "Dense noble gas used in ion thrusters, medical imaging, and high-intensity arc lamps."),

    # Period 6 (Main + Lanthanides in grid_row=9)
    _e(55, "Cs", "Cesium", 132.91, "alkali-metal", 1, 6, "s", 6, 1, "[Xe] 6s1", 0.79, "Solid", 298, 3.894, 1860, "Gold-tinted alkali metal with the lowest ionization energy of stable elements, defining the SI second."),
    _e(56, "Ba", "Barium", 137.33, "alkaline-earth-metal", 2, 6, "s", 6, 2, "[Xe] 6s2", 0.89, "Solid", 253, 5.212, 1808, "Heavy alkaline earth metal whose insoluble sulfate salt is used for gastrointestinal X-ray contrast."),
    _e(57, "La", "Lanthanum", 138.91, "lanthanide", None, 6, "f", 9, 4, "[Xe] 5d1 6s2", 1.10, "Solid", 195, 5.577, 1839, "Prototype lanthanide rare-earth metal used in high-refractive-index camera lenses and NiMH anodes."),
    _e(58, "Ce", "Cerium", 140.12, "lanthanide", None, 6, "f", 9, 5, "[Xe] 4f1 5d1 6s2", 1.12, "Solid", 185, 5.539, 1803, "Most abundant lanthanide; CeO2 acts as an oxygen-storage catalyst in catalytic converters."),
    _e(59, "Pr", "Praseodymium", 140.91, "lanthanide", None, 6, "f", 9, 6, "[Xe] 4f3 6s2", 1.13, "Solid", 247, 5.473, 1885, "Rare-earth metal used to alloy high-strength aircraft magnets and yellow didymium glass."),
    _e(60, "Nd", "Neodymium", 144.24, "lanthanide", None, 6, "f", 9, 7, "[Xe] 4f4 6s2", 1.14, "Solid", 206, 5.525, 1885, "Key component of Nd2Fe14B permanent magnets used in electric motors and wind turbines."),
    _e(61, "Pm", "Promethium", 145.0, "lanthanide", None, 6, "f", 9, 8, "[Xe] 4f5 6s2", None, "Solid", 205, 5.582, 1945, "Radioactive lanthanide with no stable isotopes, used in miniature betavoltaic nuclear batteries.", isotope_mass=True),
    _e(62, "Sm", "Samarium", 150.36, "lanthanide", None, 6, "f", 9, 9, "[Xe] 4f6 6s2", 1.17, "Solid", 238, 5.644, 1879, "Lanthanide forming SmCo5 magnets that retain magnetism at high operating temperatures."),
    _e(63, "Eu", "Europium", 151.96, "lanthanide", None, 6, "f", 9, 10, "[Xe] 4f7 6s2", None, "Solid", 231, 5.670, 1901, "Most reactive lanthanide, prized for sharp red and blue luminescence in anti-counterfeiting phosphors."),
    _e(64, "Gd", "Gadolinium", 157.25, "lanthanide", None, 6, "f", 9, 11, "[Xe] 4f7 5d1 6s2", 1.20, "Solid", 233, 6.150, 1880, "Strongly paramagnetic lanthanide with 7 unpaired 4f electrons, used in MRI contrast agents."),
    _e(65, "Tb", "Terbium", 158.93, "lanthanide", None, 6, "f", 9, 12, "[Xe] 4f9 6s2", None, "Solid", 225, 5.864, 1843, "Silvery rare-earth metal used in green phosphors and magnetostrictive Terfenol-D transducers."),
    _e(66, "Dy", "Dysprosium", 162.50, "lanthanide", None, 6, "f", 9, 13, "[Xe] 4f10 6s2", 1.22, "Solid", 228, 5.939, 1886, "High-magnetic-moment lanthanide added to neodymium magnets to prevent demagnetization at heat."),
    _e(67, "Ho", "Holmium", 164.93, "lanthanide", None, 6, "f", 9, 14, "[Xe] 4f11 6s2", 1.23, "Solid", 226, 6.022, 1878, "Possesses the highest magnetic permeability of any naturally occurring element."),
    _e(68, "Er", "Erbium", 167.26, "lanthanide", None, 6, "f", 9, 15, "[Xe] 4f12 6s2", 1.24, "Solid", 226, 6.108, 1843, "Lanthanide used to dope optical fibers for long-haul 1550 nm telecommunications amplification."),
    _e(69, "Tm", "Thulium", 168.93, "lanthanide", None, 6, "f", 9, 16, "[Xe] 4f13 6s2", 1.25, "Solid", 222, 6.184, 1879, "Least abundant non-radioactive rare-earth element, used in portable surgical lasers."),
    _e(70, "Yb", "Ytterbium", 173.05, "lanthanide", None, 6, "f", 9, 17, "[Xe] 4f14 6s2", None, "Solid", 222, 6.254, 1878, "Closed-4f-shell lanthanide used in optical lattice atomic clocks and fiber laser gain media."),
    _e(71, "Lu", "Lutetium", 174.97, "lanthanide", None, 6, "f", 9, 18, "[Xe] 4f14 5d1 6s2", 1.27, "Solid", 217, 5.426, 1907, "Densest and hardest lanthanide; Lu-177 is utilized in targeted radiopharmaceutical therapy."),

    _e(72, "Hf", "Hafnium", 178.49, "transition-metal", 4, 6, "d", 6, 4, "[Xe] 4f14 5d2 6s2", 1.30, "Solid", 208, 6.825, 1923, "High-melting transition metal whose oxide HfO2 serves as a high-k gate dielectric in modern CPUs."),
    _e(73, "Ta", "Tantalum", 180.95, "transition-metal", 5, 6, "d", 6, 5, "[Xe] 4f14 5d3 6s2", 1.50, "Solid", 200, 7.550, 1802, "Extremely acid-resistant refractory metal used in microelectronics capacitors and surgical implants."),
    _e(74, "W", "Tungsten", 183.84, "transition-metal", 6, 6, "d", 6, 6, "[Xe] 4f14 5d4 6s2", 2.36, "Solid", 193, 7.864, 1783, "Metal with the highest melting point (3422 °C) of all elements, used in filaments and carbide tooling."),
    _e(75, "Re", "Rhenium", 186.21, "transition-metal", 7, 6, "d", 6, 7, "[Xe] 4f14 5d5 6s2", 1.90, "Solid", 188, 7.833, 1925, "Ultra-rare refractory metal added to single-crystal nickel superalloys in jet turbine blades."),
    _e(76, "Os", "Osmium", 190.23, "transition-metal", 8, 6, "d", 6, 8, "[Xe] 4f14 5d6 6s2", 2.20, "Solid", 185, 8.438, 1803, "Densest naturally occurring element (~22.59 g/cm³), forming volatile OsO4 oxidizers."),
    _e(77, "Ir", "Iridium", 192.22, "transition-metal", 9, 6, "d", 6, 9, "[Xe] 4f14 5d7 6s2", 2.20, "Solid", 180, 8.967, 1803, "Most corrosion-resistant metal known and an indicator of the Cretaceous-Paleogene asteroid impact."),
    _e(78, "Pt", "Platinum", 195.08, "transition-metal", 10, 6, "d", 6, 10, "[Xe] 4f14 5d9 6s1", 2.28, "Solid", 177, 8.959, 1735, "Unreactive noble transition metal prized in fuel-cell electrocatalysis and chemotherapy drugs."),
    _e(79, "Au", "Gold", 196.97, "transition-metal", 11, 6, "d", 6, 11, "[Xe] 4f14 5d10 6s1", 2.54, "Solid", 174, 9.226, None, "Relativistic effects narrow its 5d-6s energy gap, giving gold its distinctive yellow luster and inertness."),
    _e(80, "Hg", "Mercury", 200.59, "transition-metal", 12, 6, "d", 6, 12, "[Xe] 4f14 5d10 6s2", 2.00, "Liquid", 171, 10.438, None, "Only metallic element that is liquid at standard room temperature due to relativistic 6s contraction."),
    _e(81, "Tl", "Thallium", 204.38, "post-transition-metal", 13, 6, "p", 6, 13, "[Xe] 4f14 5d10 6s2 6p1", 1.62, "Solid", 156, 6.108, 1861, "Soft post-transition metal exhibiting the inert-pair +1 oxidation state and green spectral emission."),
    _e(82, "Pb", "Lead", 207.2, "post-transition-metal", 14, 6, "p", 6, 14, "[Xe] 4f14 5d10 6s2 6p2", 2.33, "Solid", 154, 7.417, None, "Dense, malleable post-transition metal effective for ionizing radiation shielding and storage batteries."),
    _e(83, "Bi", "Bismuth", 208.98, "post-transition-metal", 15, 6, "p", 6, 15, "[Xe] 4f14 5d10 6s2 6p3", 2.02, "Solid", 143, 7.286, 1753, "Diamagnetic heavy pnictogen forming iridescent hopper crystals and low-toxicity lead-free alloys."),
    _e(84, "Po", "Polonium", 209.0, "post-transition-metal", 16, 6, "p", 6, 16, "[Xe] 4f14 5d10 6s2 6p4", 2.00, "Solid", 135, 8.417, 1898, "Intensely alpha-radioactive chalcogen discovered by Marie and Pierre Curie in 1898.", isotope_mass=True),
    _e(85, "At", "Astatine", 210.0, "metalloid", 17, 6, "p", 6, 17, "[Xe] 4f14 5d10 6s2 6p5", 2.20, "Solid", 127, 9.318, 1940, "Rarest naturally occurring element in Earth's crust; At-211 is studied for targeted alpha therapy.", isotope_mass=True),
    _e(86, "Rn", "Radon", 222.0, "noble-gas", 18, 6, "p", 6, 18, "[Xe] 4f14 5d10 6s2 6p6", 2.20, "Gas", 120, 10.749, 1900, "Radioactive noble gas generated naturally from the decay chains of radium and uranium.", isotope_mass=True),

    # Period 7 (Main + Actinides in grid_row=10)
    _e(87, "Fr", "Francium", 223.0, "alkali-metal", 1, 7, "s", 7, 1, "[Rn] 7s1", 0.70, "Solid", 348, 4.073, 1939, "Extremely radioactive alkali metal with a longest half-life of only 22 minutes (Fr-223).", isotope_mass=True),
    _e(88, "Ra", "Radium", 226.0, "alkaline-earth-metal", 2, 7, "s", 7, 2, "[Rn] 7s2", 0.90, "Solid", 283, 5.278, 1898, "Luminescent radioactive alkaline earth metal isolated from pitchblende ore by the Curies.", isotope_mass=True),
    _e(89, "Ac", "Actinium", 227.0, "actinide", None, 7, "f", 10, 4, "[Rn] 6d1 7s2", 1.10, "Solid", 195, 5.170, 1899, "Radioactive prototype actinide glowing faintly blue in air due to Cherenkov/air ionization.", isotope_mass=True),
    _e(90, "Th", "Thorium", 232.04, "actinide", None, 7, "f", 10, 5, "[Rn] 6d2 7s2", 1.30, "Solid", 180, 6.307, 1829, "Weakly radioactive primordial actinide investigated for molten-salt breeder reactors."),
    _e(91, "Pa", "Protactinium", 231.04, "actinide", None, 7, "f", 10, 6, "[Rn] 5f2 6d1 7s2", 1.50, "Solid", 180, 5.890, 1913, "Scarce, dense, and highly toxic actinide bridging thorium and uranium in the 5f series."),
    _e(92, "U", "Uranium", 238.03, "actinide", None, 7, "f", 10, 7, "[Rn] 5f3 6d1 7s2", 1.38, "Solid", 175, 6.194, 1789, "Heavy primordial actinide whose U-235 isotope sustains commercial nuclear fission reactors."),
    _e(93, "Np", "Neptunium", 237.0, "actinide", None, 7, "f", 10, 8, "[Rn] 5f4 6d1 7s2", 1.36, "Solid", 175, 6.266, 1940, "First synthetic transuranium actinide, displaying oxidation states from +3 to +7 in solution.", isotope_mass=True),
    _e(94, "Pu", "Plutonium", 244.0, "actinide", None, 7, "f", 10, 9, "[Rn] 5f6 7s2", 1.28, "Solid", 175, 6.026, 1940, "Complex actinide with six solid allotropes; Pu-238 powers deep-space radioisotope thermoelectric generators.", isotope_mass=True),
    _e(95, "Am", "Americium", 243.0, "actinide", None, 7, "f", 10, 10, "[Rn] 5f7 7s2", 1.13, "Solid", 175, 5.974, 1944, "Synthetic actinide widely used in microgram quantities inside ionization smoke detectors.", isotope_mass=True),
    _e(96, "Cm", "Curium", 247.0, "actinide", None, 7, "f", 10, 11, "[Rn] 5f7 6d1 7s2", 1.28, "Solid", 176, 5.991, 1944, "Alpha-emitting actinide used in Mars rover alpha-particle X-ray spectrometers.", isotope_mass=True),
    _e(97, "Bk", "Berkelium", 247.0, "actinide", None, 7, "f", 10, 12, "[Rn] 5f9 7s2", 1.30, "Solid", 176, 6.198, 1949, "Transuranic actinide synthesized at Berkeley and used as a target to synthesize tennessine.", isotope_mass=True),
    _e(98, "Cf", "Californium", 251.0, "actinide", None, 7, "f", 10, 13, "[Rn] 5f10 7s2", 1.30, "Solid", 176, 6.282, 1950, "Intense neutron-emitting actinide (Cf-252) used in reactor startup and mineral analysis.", isotope_mass=True),
    _e(99, "Es", "Einsteinium", 252.0, "actinide", None, 7, "f", 10, 14, "[Rn] 5f11 7s2", 1.30, "Solid", None, 6.420, 1952, "Heaviest actinide produced in weighable microgram quantities, named after Albert Einstein.", isotope_mass=True),
    _e(100, "Fm", "Fermium", 257.0, "actinide", None, 7, "f", 10, 15, "[Rn] 5f12 7s2", 1.30, "Solid", None, 6.500, 1952, "Heaviest element accessible by neutron bombardment of lighter elements.", isotope_mass=True),
    _e(101, "Md", "Mendelevium", 258.0, "actinide", None, 7, "f", 10, 16, "[Rn] 5f13 7s2", 1.30, "Unknown", None, 6.580, 1955, "Synthetic actinide named in honor of Dmitri Mendeleev, produced only atom-at-a-time.", isotope_mass=True),
    _e(102, "No", "Nobelium", 259.0, "actinide", None, 7, "f", 10, 17, "[Rn] 5f14 7s2", 1.30, "Unknown", None, 6.650, 1958, "Late actinide favoring a divalent +2 oxidation state in aqueous solution due to its filled 5f14 shell.", isotope_mass=True),
    _e(103, "Lr", "Lawrencium", 266.0, "actinide", None, 7, "f", 10, 18, "[Rn] 5f14 7s2 7p1", 1.30, "Unknown", None, 4.900, 1961, "Final member of the actinide series with relativistic stabilization of its outer 7p1 orbital.", isotope_mass=True),

    _e(104, "Rf", "Rutherfordium", 267.0, "transition-metal", 4, 7, "d", 7, 4, "[Rn] 5f14 6d2 7s2", None, "Unknown", None, 6.010, 1964, "First transactinide superheavy element; gas-phase chemistry confirms Group 4 homolog behavior.", isotope_mass=True),
    _e(105, "Db", "Dubnium", 268.0, "transition-metal", 5, 7, "d", 7, 5, "[Rn] 5f14 6d3 7s2", None, "Unknown", None, None, 1967, "Short-lived Group 5 transactinide synthesized via heavy-ion fusion reactions.", isotope_mass=True),
    _e(106, "Sg", "Seaborgium", 269.0, "transition-metal", 6, 7, "d", 7, 6, "[Rn] 5f14 6d4 7s2", None, "Unknown", None, None, 1974, "Superheavy Group 6 element shown to form hexacarbonyl complexes analogous to Mo and W.", isotope_mass=True),
    _e(107, "Bh", "Bohrium", 270.0, "transition-metal", 7, 7, "d", 7, 7, "[Rn] 5f14 6d5 7s2", None, "Unknown", None, None, 1981, "Synthetic Group 7 transactinide named after quantum pioneer Niels Bohr.", isotope_mass=True),
    _e(108, "Hs", "Hassium", 277.0, "transition-metal", 8, 7, "d", 7, 8, "[Rn] 5f14 6d6 7s2", None, "Unknown", None, None, 1984, "Group 8 transactinide observed to form volatile tetroxide HsO4 similar to osmium.", isotope_mass=True),
    _e(109, "Mt", "Meitnerium", 278.0, "unknown", 9, 7, "d", 7, 9, "[Rn] 5f14 6d7 7s2", None, "Unknown", None, None, 1982, "Superheavy Group 9 element named after Lise Meitner; bulk chemical properties remain unmeasured.", isotope_mass=True),
    _e(110, "Ds", "Darmstadtium", 281.0, "unknown", 10, 7, "d", 7, 10, "[Rn] 5f14 6d8 7s2", None, "Unknown", None, None, 1994, "Extremely short-lived Group 10 element synthesized at GSI Darmstadt.", isotope_mass=True),
    _e(111, "Rg", "Roentgenium", 282.0, "unknown", 11, 7, "d", 7, 11, "[Rn] 5f14 6d9 7s2", None, "Unknown", None, None, 1994, "Synthetic Group 11 superheavy element named after Wilhelm Röntgen.", isotope_mass=True),
    _e(112, "Cn", "Copernicium", 285.0, "unknown", 12, 7, "d", 7, 12, "[Rn] 5f14 6d10 7s2", None, "Unknown", None, None, 1996, "Group 12 superheavy element exhibiting high volatility influenced by strong relativistic effects.", isotope_mass=True),
    _e(113, "Nh", "Nihonium", 286.0, "unknown", 13, 7, "p", 7, 13, "[Rn] 5f14 6d10 7s2 7p1", None, "Unknown", None, None, 2004, "First element discovered in Asia (RIKEN, Japan), positioned in Group 13.", isotope_mass=True),
    _e(114, "Fl", "Flerovium", 289.0, "unknown", 14, 7, "p", 7, 14, "[Rn] 5f14 6d10 7s2 7p2", None, "Unknown", None, None, 1998, "Group 14 superheavy element near the predicted island of nuclear stability.", isotope_mass=True),
    _e(115, "Mc", "Moscovium", 290.0, "unknown", 15, 7, "p", 7, 15, "[Rn] 5f14 6d10 7s2 7p3", None, "Unknown", None, None, 2003, "Synthetic Group 15 element decaying rapidly via alpha emission to nihonium.", isotope_mass=True),
    _e(116, "Lv", "Livermorium", 293.0, "unknown", 16, 7, "p", 7, 16, "[Rn] 5f14 6d10 7s2 7p4", None, "Unknown", None, None, 2000, "Group 16 superheavy element synthesized by bombarding curium-248 with calcium-48.", isotope_mass=True),
    _e(117, "Ts", "Tennessine", 294.0, "unknown", 17, 7, "p", 7, 17, "[Rn] 5f14 6d10 7s2 7p5", None, "Unknown", None, None, 2010, "Second-heaviest known element, positioned in Group 17 with strong spin-orbit coupling.", isotope_mass=True),
    _e(118, "Og", "Oganesson", 294.0, "unknown", 18, 7, "p", 7, 18, "[Rn] 5f14 6d10 7s2 7p6", None, "Unknown", None, None, 2002, "Heaviest element on the periodic table (Z=118), sitting in Group 18 with predicted relativistic reactivity.", isotope_mass=True),
]


def validate_elements_dataset(records: list[dict] | None = None) -> list[ElementRecord]:
    """Validate all 118 element records for completeness, uniqueness, and grid integrity."""
    source = RAW_ELEMENTS if records is None else records
    validated = [ElementRecord(**item) for item in source]

    if len(validated) != 118:
        raise ValueError(f"Expected exactly 118 elements, found {len(validated)}")

    atomic_numbers = [el.atomic_number for el in validated]
    if atomic_numbers != list(range(1, 119)):
        raise ValueError("Atomic numbers must strictly cover 1..118 in order")

    symbols = {el.symbol for el in validated}
    names = {el.name for el in validated}
    coords = {(el.grid_row, el.grid_col) for el in validated}

    if len(symbols) != 118:
        raise ValueError("Duplicate chemical symbols detected")
    if len(names) != 118:
        raise ValueError("Duplicate element names detected")
    if len(coords) != 118:
        raise ValueError("Overlapping periodic table (grid_row, grid_col) coordinates detected")

    return validated


VALIDATED_ELEMENTS: list[ElementRecord] = validate_elements_dataset()
