"""Verified chemistry question generator backed by VALIDATED_ELEMENTS and periodic principles."""

import random
from dataclasses import dataclass

from app.data.elements_data import VALIDATED_ELEMENTS, ElementRecord
from app.services.element_service import CATEGORY_LABELS

TOPICS = [
    "Element Symbols & Identities",
    "Periodic Families & Classification",
    "Electron Configuration & Orbitals",
    "Periodic Trends",
    "Atomic Mass & Physical States",
]

DIFFICULTIES = ("easy", "medium", "advanced")

TIME_LIMIT_BY_DIFFICULTY = {
    "easy": 25,
    "medium": 30,
    "advanced": 35,
}


@dataclass(frozen=True)
class QuizQuestion:
    """Immutable quiz question record."""

    id: str
    topic: str
    difficulty: str
    prompt: str
    options: list[str]
    correct_answer: str
    explanation: str
    time_limit_sec: int


def _pick_distractors(
    rng: random.Random,
    pool: list[str],
    correct: str,
    count: int = 3,
) -> list[str]:
    candidates = [item for item in dict.fromkeys(pool) if item != correct]
    chosen = rng.sample(candidates, count)
    options = chosen + [correct]
    rng.shuffle(options)
    return options


def _build_question_bank() -> list[QuizQuestion]:
    rng = random.Random(2026)
    questions: list[QuizQuestion] = []
    by_z: dict[int, ElementRecord] = {el.atomic_number: el for el in VALIDATED_ELEMENTS}

    # 1. Element Symbols & Identities
    symbol_targets = {
        "easy": [1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 26, 29, 30],
        "medium": [22, 24, 25, 27, 28, 33, 35, 36, 38, 42, 47, 50, 53, 54, 56],
        "advanced": [43, 45, 46, 51, 52, 74, 76, 78, 79, 80, 82, 83, 86, 92, 106],
    }
    all_symbols = [el.symbol for el in VALIDATED_ELEMENTS]
    all_names = [el.name for el in VALIDATED_ELEMENTS]

    for diff, z_list in symbol_targets.items():
        for idx, z in enumerate(z_list):
            el = by_z[z]
            if idx % 2 == 0:
                options = _pick_distractors(rng, all_symbols, el.symbol)
                questions.append(
                    QuizQuestion(
                        id=f"sym-{diff}-{z}",
                        topic="Element Symbols & Identities",
                        difficulty=diff,
                        prompt=f"What is the official IUPAC chemical symbol for {el.name} (Z = {el.atomic_number})?",
                        options=options,
                        correct_answer=el.symbol,
                        explanation=f"{el.name} has atomic number {el.atomic_number} and carries the IUPAC symbol {el.symbol}. {el.summary}",
                        time_limit_sec=TIME_LIMIT_BY_DIFFICULTY[diff],
                    )
                )
            else:
                options = _pick_distractors(rng, all_names, el.name)
                questions.append(
                    QuizQuestion(
                        id=f"name-{diff}-{z}",
                        topic="Element Symbols & Identities",
                        difficulty=diff,
                        prompt=f"Which element corresponds to the chemical symbol '{el.symbol}' at Period {el.period}?",
                        options=options,
                        correct_answer=el.name,
                        explanation=f"The symbol '{el.symbol}' denotes {el.name} (atomic number {el.atomic_number}, {CATEGORY_LABELS[el.category]}).",
                        time_limit_sec=TIME_LIMIT_BY_DIFFICULTY[diff],
                    )
                )

    # 2. Periodic Families & Classification
    family_targets = {
        "easy": [2, 3, 10, 11, 12, 14, 18, 19, 20, 26, 29, 36],
        "medium": [4, 5, 13, 21, 24, 32, 33, 38, 47, 50, 54, 56],
        "advanced": [51, 52, 57, 60, 64, 71, 81, 83, 89, 92, 94, 103],
    }
    family_labels = list(dict.fromkeys(CATEGORY_LABELS[el.category] for el in VALIDATED_ELEMENTS if el.category != "unknown"))

    for diff, z_list in family_targets.items():
        for z in z_list:
            el = by_z[z]
            correct_label = CATEGORY_LABELS[el.category]
            options = _pick_distractors(rng, family_labels, correct_label)
            questions.append(
                QuizQuestion(
                    id=f"fam-{diff}-{z}",
                    topic="Periodic Families & Classification",
                    difficulty=diff,
                    prompt=f"To which periodic family does {el.name} ({el.symbol}, Z = {el.atomic_number}) belong?",
                    options=options,
                    correct_answer=correct_label,
                    explanation=f"{el.name} ({el.symbol}) sits in Period {el.period}, {el.block}-block and is classified under {correct_label}.",
                    time_limit_sec=TIME_LIMIT_BY_DIFFICULTY[diff],
                )
            )

    # 3. Electron Configuration & Orbitals
    econfig_targets = {
        "easy": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
        "medium": [11, 12, 13, 14, 16, 17, 18, 20, 24, 26, 29, 30],
        "advanced": [35, 36, 42, 46, 47, 54, 57, 64, 79, 80, 82, 92],
    }
    for diff, z_list in econfig_targets.items():
        pool = [by_z[z_item].electron_configuration for z_item in z_list] + [
            "[Ar] 3d4 4s2",
            "[Ar] 3d9 4s2",
            "[Kr] 4d8 5s2",
            "[Xe] 4f14 5d9 6s2",
        ]
        for z in z_list:
            el = by_z[z]
            options = _pick_distractors(rng, pool, el.electron_configuration)
            extra = ""
            if el.atomic_number in (24, 29, 42, 46, 47, 79):
                extra = " Note the exchange/closed-shell stability of half-filled or filled d-subshells."
            questions.append(
                QuizQuestion(
                    id=f"ec-{diff}-{z}",
                    topic="Electron Configuration & Orbitals",
                    difficulty=diff,
                    prompt=f"What is the ground-state electron configuration of {el.name} ({el.symbol}, Z = {el.atomic_number})?",
                    options=options,
                    correct_answer=el.electron_configuration,
                    explanation=f"A neutral {el.name} atom has {el.atomic_number} electrons arranged as {el.electron_configuration}.{extra}",
                    time_limit_sec=TIME_LIMIT_BY_DIFFICULTY[diff],
                )
            )

    # 4. Periodic Trends (quantitative from dataset + conceptual chemistry)
    trend_questions = [
        # Easy
        QuizQuestion(
            id="tr-easy-1",
            topic="Periodic Trends",
            difficulty="easy",
            prompt="Which element has the highest Pauling electronegativity on the periodic table?",
            options=["Oxygen (O)", "Fluorine (F)", "Chlorine (Cl)", "Nitrogen (N)"],
            correct_answer="Fluorine (F)",
            explanation=f"Fluorine has the highest Pauling electronegativity ({by_z[9].electronegativity}) due to its high effective nuclear charge and compact 2p valence shell.",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="tr-easy-2",
            topic="Periodic Trends",
            difficulty="easy",
            prompt="Moving down Group 1 (Li -> Na -> K -> Rb -> Cs), how does atomic radius change?",
            options=[
                "Increases due to additional electron shells",
                "Decreases due to stronger nuclear pull",
                "Remains constant across all periods",
                "Alternates up and down every period",
            ],
            correct_answer="Increases due to additional electron shells",
            explanation="Each step down a group adds a new principal energy shell (n), expanding atomic radius (Li: 167 pm -> Na: 190 pm -> K: 243 pm -> Cs: 298 pm).",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="tr-easy-3",
            topic="Periodic Trends",
            difficulty="easy",
            prompt="Which Period 1 element has the highest first ionization energy in the entire periodic table?",
            options=["Hydrogen (H)", "Helium (He)", "Neon (Ne)", "Fluorine (F)"],
            correct_answer="Helium (He)",
            explanation=f"Helium's closed 1s2 shell experiences minimal shielding, giving it the highest 1st ionization energy ({by_z[2].ionization_energy_ev} eV).",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="tr-easy-4",
            topic="Periodic Trends",
            difficulty="easy",
            prompt="Moving left to right across Period 2 (Li to F), atomic radius generally:",
            options=[
                "Decreases as effective nuclear charge increases",
                "Increases as more electrons are added",
                "Remains identical from Li to F",
                "Doubles at Carbon",
            ],
            correct_answer="Decreases as effective nuclear charge increases",
            explanation="Across Period 2, electrons enter the same n=2 shell while nuclear charge rises, pulling electrons closer (Li: 167 pm down to F: 42 pm).",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="tr-easy-5",
            topic="Periodic Trends",
            difficulty="easy",
            prompt="Which alkali metal has a lower first ionization energy: Lithium (Li), Sodium (Na), or Potassium (K)?",
            options=["Lithium (Li)", "Sodium (Na)", "Potassium (K)", "All three are identical"],
            correct_answer="Potassium (K)",
            explanation=f"K has its 4s1 valence electron farthest from the nucleus, giving it a lower 1st IE ({by_z[19].ionization_energy_ev} eV) than Na ({by_z[11].ionization_energy_ev} eV) and Li ({by_z[3].ionization_energy_ev} eV).",
            time_limit_sec=25,
        ),
        # Medium
        QuizQuestion(
            id="tr-med-1",
            topic="Periodic Trends",
            difficulty="medium",
            prompt="Among Period 3 elements Na, Mg, Si, and Cl, which has the smallest atomic radius?",
            options=["Sodium (Na)", "Magnesium (Mg)", "Silicon (Si)", "Chlorine (Cl)"],
            correct_answer="Chlorine (Cl)",
            explanation=f"Chlorine sits farthest right among those Period 3 elements with a radius of {by_z[17].atomic_radius_pm} pm versus Na ({by_z[11].atomic_radius_pm} pm).",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="tr-med-2",
            topic="Periodic Trends",
            difficulty="medium",
            prompt="Which halogen exhibits the highest first ionization energy?",
            options=["Fluorine (F)", "Chlorine (Cl)", "Bromine (Br)", "Iodine (I)"],
            correct_answer="Fluorine (F)",
            explanation=f"Fluorine ({by_z[9].ionization_energy_ev} eV) holds its 2p electrons far more tightly than Cl ({by_z[17].ionization_energy_ev} eV), Br ({by_z[35].ionization_energy_ev} eV), or I ({by_z[53].ionization_energy_ev} eV).",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="tr-med-3",
            topic="Periodic Trends",
            difficulty="medium",
            prompt="Compare Pauling electronegativity: which ordering from lowest to highest is scientifically accurate?",
            options=[
                "Cs < Na < C < O < F",
                "F < O < C < Na < Cs",
                "Na < Cs < O < C < F",
                "C < Na < Cs < F < O",
            ],
            correct_answer="Cs < Na < C < O < F",
            explanation=f"Pauling values increase from bottom-left to top-right: Cs ({by_z[55].electronegativity}) < Na ({by_z[11].electronegativity}) < C ({by_z[6].electronegativity}) < O ({by_z[8].electronegativity}) < F ({by_z[9].electronegativity}).",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="tr-med-4",
            topic="Periodic Trends",
            difficulty="medium",
            prompt="Which Period 4 transition metal has a higher Pauling electronegativity than Iron (1.83) and Copper (1.90)?",
            options=["Scandium (Sc)", "Titanium (Ti)", "Nickel (Ni)", "Zinc (Zn)"],
            correct_answer="Nickel (Ni)",
            explanation=f"Nickel has a Pauling electronegativity of {by_z[28].electronegativity}, slightly exceeding Fe ({by_z[26].electronegativity}), Cu ({by_z[29].electronegativity}), Ti ({by_z[22].electronegativity}), and Zn ({by_z[30].electronegativity}).",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="tr-med-5",
            topic="Periodic Trends",
            difficulty="medium",
            prompt="Why is Argon's Pauling electronegativity omitted (null) in strict empirical datasets?",
            options=[
                "Argon rarely forms stable covalent bonds to measure bond polarity",
                "Argon has zero protons in its nucleus",
                "Argon is a liquid metal at room temperature",
                "Argon has only one electron",
            ],
            correct_answer="Argon rarely forms stable covalent bonds to measure bond polarity",
            explanation="Pauling electronegativity is derived from covalent bond dissociation energies; light noble gases He, Ne, and Ar do not form stable neutral compounds under standard conditions.",
            time_limit_sec=30,
        ),
        # Advanced
        QuizQuestion(
            id="tr-adv-1",
            topic="Periodic Trends",
            difficulty="advanced",
            prompt="Why is the first ionization energy of Nitrogen (14.53 eV) higher than that of Oxygen (13.62 eV)?",
            options=[
                "Oxygen has spin-paired electrons in a 2p orbital, introducing inter-electronic repulsion",
                "Nitrogen has a smaller nuclear charge than Oxygen",
                "Oxygen's valence electron is in the 3s subshell",
                "Nitrogen is a noble gas with a full octet",
            ],
            correct_answer="Oxygen has spin-paired electrons in a 2p orbital, introducing inter-electronic repulsion",
            explanation="Nitrogen has a half-filled 2p3 subshell with three parallel spins, whereas Oxygen's 4th 2p electron must pair in an occupied orbital, lowering the energy needed to remove it.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="tr-adv-2",
            topic="Periodic Trends",
            difficulty="advanced",
            prompt="Why does Beryllium (9.32 eV) have a higher first ionization energy than Boron (8.30 eV)?",
            options=[
                "Boron's 2p1 electron is higher in energy and shielded by the filled 2s2 subshell",
                "Boron has a larger atomic mass than Beryllium",
                "Beryllium has an incomplete 1s subshell",
                "Boron loses a 1s core electron first",
            ],
            correct_answer="Boron's 2p1 electron is higher in energy and shielded by the filled 2s2 subshell",
            explanation="Removing an electron from Boron's 2p orbital requires less energy than breaking Beryllium's penetrating, paired 2s2 subshell.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="tr-adv-3",
            topic="Periodic Trends",
            difficulty="advanced",
            prompt="Why are Zirconium (206 pm) and Hafnium (208 pm) nearly identical in atomic radius despite Hafnium having an extra shell?",
            options=[
                "Lanthanide contraction due to poor nuclear shielding by 4f electrons",
                "Hafnium has fewer protons than Zirconium",
                "Zirconium is a noble gas at STP",
                "Hafnium lacks d-orbital electrons",
            ],
            correct_answer="Lanthanide contraction due to poor nuclear shielding by 4f electrons",
            explanation="The 14 intervening 4f electrons in the lanthanide series shield nuclear charge poorly, pulling Period 6 d-block shells inward so Hf closely matches Zr.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="tr-adv-4",
            topic="Periodic Trends",
            difficulty="advanced",
            prompt="Which relativistic effect explains why Mercury (Hg) is a liquid at 298 K and Gold (Au) appears yellow?",
            options=[
                "Relativistic contraction of s orbitals and expansion/destabilization of 5d orbitals",
                "Complete absence of 4f electrons in Period 6",
                "Weak hydrogen bonding between metallic Hg atoms",
                "Identical electronegativity to Helium",
            ],
            correct_answer="Relativistic contraction of s orbitals and expansion/destabilization of 5d orbitals",
            explanation="In heavy Period 6 nuclei (Z=79, 80), high inner-electron speeds contract 6s orbitals—weakening Hg-Hg metallic bonding and narrowing Au's 5d-6s optical gap.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="tr-adv-5",
            topic="Periodic Trends",
            difficulty="advanced",
            prompt="Among Cs (3.89 eV), K (4.34 eV), Na (5.14 eV), and Fr (4.07 eV), why is Francium's 1st IE slightly higher than Cesium's?",
            options=[
                "Relativistic contraction stabilizes Francium's valence 7s1 orbital",
                "Francium has a smaller atomic number than Cesium",
                "Cesium has a filled 6p6 shell",
                "Francium is a gas at standard conditions",
            ],
            correct_answer="Relativistic contraction stabilizes Francium's valence 7s1 orbital",
            explanation="At Z = 87, relativistic mass increase contracts the 7s orbital closer to the nucleus, raising Fr's 1st IE (4.073 eV) slightly above Cs (3.894 eV).",
            time_limit_sec=35,
        ),
    ]
    questions.extend(trend_questions)

    # 5. Atomic Mass & Physical States
    state_mass_questions = [
        QuizQuestion(
            id="sm-easy-1",
            topic="Atomic Mass & Physical States",
            difficulty="easy",
            prompt="Which two chemical elements are liquids at standard room temperature (298 K)?",
            options=[
                "Bromine (Br) and Mercury (Hg)",
                "Gallium (Ga) and Cesium (Cs)",
                "Chlorine (Cl) and Iodine (I)",
                "Sodium (Na) and Phosphorus (P)",
            ],
            correct_answer="Bromine (Br) and Mercury (Hg)",
            explanation="Only Bromine (Z=35, nonmetal) and Mercury (Z=80, metal) are liquids at standard 298 K temperature and 1 atm pressure.",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="sm-easy-2",
            topic="Atomic Mass & Physical States",
            difficulty="easy",
            prompt="Which of the following elements is a gas at standard temperature and pressure (STP)?",
            options=["Nitrogen (N)", "Carbon (C)", "Sulfur (S)", "Silicon (Si)"],
            correct_answer="Nitrogen (N)",
            explanation="Nitrogen exists as diatomic N2 gas at STP, whereas Carbon, Sulfur, and Silicon are solids.",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="sm-easy-3",
            topic="Atomic Mass & Physical States",
            difficulty="easy",
            prompt="What is the standard atomic mass of Carbon (C, Z = 6)?",
            options=["12.011 u", "14.007 u", "15.999 u", "10.81 u"],
            correct_answer="12.011 u",
            explanation="Carbon's standard IUPAC atomic weight is 12.011 u, reflecting its natural mixture of C-12 and C-13 isotopes.",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="sm-easy-4",
            topic="Atomic Mass & Physical States",
            difficulty="easy",
            prompt="Which element is the lightest solid metal at room temperature?",
            options=["Lithium (Li)", "Aluminum (Al)", "Magnesium (Mg)", "Sodium (Na)"],
            correct_answer="Lithium (Li)",
            explanation=f"Lithium (Z = 3, atomic mass {by_z[3].atomic_mass} u) is the least dense solid element under standard conditions.",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="sm-easy-5",
            topic="Atomic Mass & Physical States",
            difficulty="easy",
            prompt="Which halogen is a solid at standard room temperature?",
            options=["Iodine (I)", "Fluorine (F)", "Chlorine (Cl)", "Bromine (Br)"],
            correct_answer="Iodine (I)",
            explanation="Down Group 17, intermolecular dispersion forces strengthen: F and Cl are gases, Br is liquid, and Iodine (Z=53) is a solid.",
            time_limit_sec=25,
        ),
        QuizQuestion(
            id="sm-med-1",
            topic="Atomic Mass & Physical States",
            difficulty="medium",
            prompt="How many elements in the entire periodic table are gases at STP (excluding unmeasured synthetic superheavies)?",
            options=["11 elements", "6 elements", "18 elements", "2 elements"],
            correct_answer="11 elements",
            explanation="Exactly 11 elements are gases at STP: H, He, N, O, F, Ne, Cl, Ar, Kr, Xe, and Rn.",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="sm-med-2",
            topic="Atomic Mass & Physical States",
            difficulty="medium",
            prompt="What is the standard atomic mass of Iron (Fe, Z = 26)?",
            options=["55.845 u", "58.933 u", "63.546 u", "51.996 u"],
            correct_answer="55.845 u",
            explanation=f"Iron has atomic number 26 and standard atomic weight {by_z[26].atomic_mass} u.",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="sm-med-3",
            topic="Atomic Mass & Physical States",
            difficulty="medium",
            prompt="Which pair of elements exhibits an atomic-mass inversion where the higher-Z element has a lower standard atomic weight?",
            options=[
                "Tellurium (Te, Z=52) and Iodine (I, Z=53)",
                "Carbon (C, Z=6) and Nitrogen (N, Z=7)",
                "Sodium (Na, Z=11) and Magnesium (Mg, Z=12)",
                "Neon (Ne, Z=10) and Argon (Ar, Z=18)",
            ],
            correct_answer="Tellurium (Te, Z=52) and Iodine (I, Z=53)",
            explanation=f"Tellurium ({by_z[52].atomic_mass} u) is heavier on average than Iodine ({by_z[53].atomic_mass} u) because Te has abundant neutron-rich isotopes.",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="sm-med-4",
            topic="Atomic Mass & Physical States",
            difficulty="medium",
            prompt="What is the standard atomic mass of Gold (Au, Z = 79)?",
            options=["196.97 u", "195.08 u", "200.59 u", "183.84 u"],
            correct_answer="196.97 u",
            explanation=f"Gold has a single stable isotope (Au-197) giving an IUPAC atomic weight of {by_z[79].atomic_mass} u.",
            time_limit_sec=30,
        ),
        QuizQuestion(
            id="sm-adv-1",
            topic="Atomic Mass & Physical States",
            difficulty="advanced",
            prompt="Which element is the lightest chemical element with NO stable isotopes?",
            options=["Technetium (Tc, Z=43)", "Promethium (Pm, Z=61)", "Polonium (Po, Z=84)", "Uranium (U, Z=92)"],
            correct_answer="Technetium (Tc, Z=43)",
            explanation="Technetium (Z=43) is the lightest element lacking any stable isotope; periodic tables list [98], the mass number of its longest-lived isotope.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="sm-adv-2",
            topic="Atomic Mass & Physical States",
            difficulty="advanced",
            prompt="Why is the physical state of Oganesson (Z = 118) listed as 'Unknown' in strict chemistry datasets?",
            options=[
                "Only a few atoms have ever been synthesized with millisecond half-lives, preventing bulk measurement",
                "It is forbidden by IUPAC to assign states to Group 18 elements",
                "It only exists inside stars as plasma",
                "Its atomic mass has not been assigned a mass number",
            ],
            correct_answer="Only a few atoms have ever been synthesized with millisecond half-lives, preventing bulk measurement",
            explanation="Superheavy elements like Og-294 (half-life ~0.7 ms) have never been accumulated in bulk, so their STP phase cannot be directly measured.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="sm-adv-3",
            topic="Atomic Mass & Physical States",
            difficulty="advanced",
            prompt="Which transition metal has the highest melting point (3422 °C) and an atomic mass of 183.84 u?",
            options=["Tungsten (W)", "Osmium (Os)", "Rhenium (Re)", "Tantalum (Ta)"],
            correct_answer="Tungsten (W)",
            explanation=f"Tungsten (W, Z=74, mass {by_z[74].atomic_mass} u) has strong metallic bonding from half-filled 5d4 orbitals, yielding the highest melting point among metals.",
            time_limit_sec=35,
        ),
        QuizQuestion(
            id="sm-adv-4",
            topic="Atomic Mass & Physical States",
            difficulty="advanced",
            prompt="Which lanthanide is the only member of the 4f series with no stable isotopes?",
            options=["Promethium (Pm, Z=61)", "Europium (Eu, Z=63)", "Gadolinium (Gd, Z=64)", "Lutetium (Lu, Z=71)"],
            correct_answer="Promethium (Pm, Z=61)",
            explanation="Promethium (Z=61) has no stable isotopes; its longest-lived isotope is Pm-145 with a half-life of ~17.7 years.",
            time_limit_sec=35,
        ),
    ]
    questions.extend(state_mass_questions)

    return questions


QUESTION_BANK: list[QuizQuestion] = _build_question_bank()
QUESTION_BY_ID: dict[str, QuizQuestion] = {q.id: q for q in QUESTION_BANK}
