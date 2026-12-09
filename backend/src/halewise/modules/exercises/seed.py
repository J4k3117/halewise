# SPDX-License-Identifier: AGPL-3.0-only

"""Built-in exercise library and its idempotent loading.

The library holds about 170 common gym exercises with German and English names. Selection and muscle groups follow the
public-domain ``free-exercise-db`` (https://github.com/yuhonas/free-exercise-db), condensed to the muscle groups
of :data:`halewise.modules.exercises.ports.MUSCLE_GROUPS` (lats, upper and lower back, the three delt heads and
the adductors are separate) and named the way gyms call them. The table stores the German name; the English
name lives in code (:data:`ENGLISH_NAMES`) and the service picks the one of the user's language.

:func:`seed_exercises` upserts the library by ``slug``: it runs at every app start, adds new entries and updates
changed ones, and never touches custom exercises.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from halewise.core.i18n import Language
from halewise.core.ids import new_id
from halewise.modules.exercises.models import ExercisesExercise
from halewise.modules.exercises.ports import Equipment, ExerciseKind, MuscleGroup

ENGLISH_NAMES: Final[Mapping[str, str]] = {
    # Chest
    "bankdruecken": "Bench Press",
    "bankdruecken-kurzhantel": "Dumbbell Bench Press",
    "schraegbankdruecken": "Incline Bench Press",
    "schraegbankdruecken-kurzhantel": "Incline Dumbbell Press",
    "negativbankdruecken": "Decline Bench Press",
    "negativbankdruecken-kurzhantel": "Decline Dumbbell Press",
    "bankdruecken-multipresse": "Smith Machine Bench Press",
    "schraegbankdruecken-multipresse": "Smith Machine Incline Press",
    "brustpresse-maschine": "Chest Press (Machine)",
    "schraege-brustpresse-maschine": "Incline Chest Press (Machine)",
    "butterfly-maschine": "Pec Deck Fly (Machine)",
    "fliegende-kurzhantel": "Dumbbell Fly",
    "schraegbank-fliegende-kurzhantel": "Incline Dumbbell Fly",
    "cable-crossover": "Cable Crossover",
    "kabelzug-fliegende-von-unten": "Low-to-High Cable Fly",
    "kabelzug-brustpresse": "Cable Chest Press",
    "liegestuetze": "Push-ups",
    "dips-brust": "Chest Dips",
    "pullover-kurzhantel": "Dumbbell Pullover",
    "landmine-press": "Landmine Press",
    # Back
    "klimmzuege": "Pull-ups",
    "klimmzuege-untergriff": "Chin-ups",
    "klimmzuege-maschine": "Assisted Pull-ups (Machine)",
    "latziehen": "Lat Pulldown",
    "latziehen-eng": "Close-Grip Lat Pulldown (V-Grip)",
    "latziehen-untergriff": "Underhand Lat Pulldown",
    "latziehen-einarmig": "Single-Arm Lat Pulldown",
    "latziehen-maschine": "Machine Lat Pulldown",
    "rudern-kabel": "Seated Cable Row",
    "rudern-kabel-breit": "Wide-Grip Cable Row",
    "langhantelrudern": "Bent-Over Barbell Row",
    "pendlay-rudern": "Pendlay Row",
    "kurzhantelrudern-einarmig": "Single-Arm Dumbbell Row",
    "brustgestuetztes-rudern": "Chest-Supported Dumbbell Row",
    "t-bar-rudern": "T-Bar Row",
    "rudern-maschine": "Machine Row",
    "rudern-multipresse": "Smith Machine Row",
    "rudern-im-hang": "Inverted Row (Australian Pull-ups)",
    "ueberzuege-kabel": "Straight-Arm Pulldown",
    "kreuzheben": "Deadlift",
    "rack-pulls": "Rack Pulls",
    "hyperextensions": "Back Extensions (Hyperextensions)",
    "rueckenstrecker-maschine": "Back Extension (Machine)",
    "shrugs-langhantel": "Barbell Shrugs",
    "shrugs-kurzhantel": "Dumbbell Shrugs",
    "rudergeraet": "Rowing Machine",
    # Shoulders
    "schulterdruecken-langhantel": "Overhead Press (Military Press)",
    "schulterdruecken-kurzhantel": "Dumbbell Shoulder Press",
    "schulterdruecken-maschine": "Machine Shoulder Press",
    "schulterdruecken-multipresse": "Smith Machine Shoulder Press",
    "arnold-press": "Arnold Press",
    "push-press": "Push Press",
    "seitheben-kurzhantel": "Dumbbell Lateral Raise",
    "seitheben-kabel": "Cable Lateral Raise",
    "seitheben-maschine": "Machine Lateral Raise",
    "frontheben-kurzhantel": "Dumbbell Front Raise",
    "frontheben-scheibe": "Plate Front Raise",
    "frontheben-kabel": "Cable Front Raise",
    "reverse-butterfly-maschine": "Reverse Pec Deck (Machine)",
    "vorgebeugtes-seitheben": "Bent-Over Dumbbell Rear Delt Raise",
    "reverse-fliegende-kabel": "Cable Reverse Fly",
    "face-pulls": "Face Pulls",
    "aufrechtes-rudern": "Upright Row",
    "aufrechtes-rudern-kabel": "Cable Upright Row",
    "pike-liegestuetze": "Pike Push-ups",
    "battle-ropes": "Battle Ropes",
    # Biceps
    "bizepscurls-langhantel": "Barbell Curl",
    "bizepscurls-kurzhantel": "Dumbbell Curl",
    "sz-curls": "EZ-Bar Curl",
    "hammercurls": "Hammer Curl",
    "hammercurls-seil": "Cable Rope Hammer Curl",
    "konzentrationscurls": "Concentration Curl",
    "scottcurls": "Preacher Curl",
    "bizepscurls-maschine": "Machine Biceps Curl",
    "bizepscurls-kabel": "Cable Biceps Curl",
    "schraegbank-curls": "Incline Dumbbell Curl",
    "spider-curls": "Spider Curl",
    "bayesian-curls": "Bayesian Cable Curl",
    "drag-curls": "Drag Curl",
    # Triceps
    "trizepsdruecken-kabel": "Triceps Pushdown",
    "trizepsdruecken-seil": "Rope Triceps Pushdown",
    "trizepsdruecken-einarmig": "Single-Arm Cable Pushdown",
    "ueberkopf-trizepsstrecken-kabel": "Overhead Cable Triceps Extension",
    "ueberkopf-trizepsdruecken-kurzhantel": "Overhead Dumbbell Triceps Extension",
    "french-press": "Skull Crusher (EZ Bar)",
    "french-press-kurzhantel": "Dumbbell Skull Crusher",
    "trizeps-kickbacks": "Triceps Kickbacks",
    "barrendips": "Triceps Dips",
    "bankdips": "Bench Dips",
    "dip-maschine": "Dip Machine",
    "trizepsstrecken-maschine": "Machine Triceps Extension",
    "enges-bankdruecken": "Close-Grip Bench Press",
    "diamant-liegestuetze": "Diamond Push-ups",
    "jm-press": "JM Press",
    # Forearms
    "handgelenkcurls": "Wrist Curl",
    "reverse-handgelenkcurls": "Reverse Wrist Curl",
    "reverse-curls": "Reverse Curl",
    "farmers-walk": "Farmer's Walk",
    "dead-hang": "Dead Hang",
    "unterarmroller": "Wrist Roller",
    # Quads
    "kniebeuge": "Squat",
    "frontkniebeuge": "Front Squat",
    "kniebeuge-multipresse": "Smith Machine Squat",
    "goblet-squat": "Goblet Squat",
    "kniebeuge-ohne-gewicht": "Air Squats",
    "beinpresse": "Leg Press",
    "beinpresse-horizontal": "Horizontal Leg Press",
    "hackenschmidt-kniebeuge": "Hack Squat",
    "pendel-kniebeuge": "Pendulum Squat (Machine)",
    "beinstrecker": "Leg Extension (Machine)",
    "ausfallschritte-kurzhantel": "Dumbbell Lunges",
    "ausfallschritte-langhantel": "Barbell Lunges",
    "gehende-ausfallschritte": "Walking Lunges",
    "bulgarische-kniebeuge": "Bulgarian Split Squat",
    "step-ups": "Dumbbell Step-ups",
    "sissy-squat": "Sissy Squat",
    "wandsitzen": "Wall Sit",
    "adduktoren-maschine": "Hip Adduction (Machine)",
    "box-jumps": "Box Jumps",
    "thruster": "Thruster",
    "umsetzen": "Power Clean",
    "schlitten-schieben": "Sled Push",
    "burpees": "Burpees",
    # Hamstrings
    "rumaenisches-kreuzheben": "Romanian Deadlift",
    "rumaenisches-kreuzheben-kurzhantel": "Dumbbell Romanian Deadlift",
    "einbeiniges-rumaenisches-kreuzheben": "Single-Leg Romanian Deadlift",
    "kreuzheben-gestreckte-beine": "Stiff-Leg Deadlift",
    "beinbeuger-liegend": "Lying Leg Curl (Machine)",
    "beinbeuger-sitzend": "Seated Leg Curl (Machine)",
    "beinbeuger-stehend": "Standing Leg Curl (Machine)",
    "good-mornings": "Good Mornings",
    "nordic-curls": "Nordic Curls",
    "glute-ham-raise": "Glute-Ham Raise",
    # Glutes
    "hip-thrust": "Hip Thrust",
    "hip-thrust-maschine": "Machine Hip Thrust",
    "glute-bridge": "Glute Bridge",
    "abduktoren-maschine": "Hip Abduction (Machine)",
    "kickbacks-kabel": "Cable Glute Kickbacks",
    "pull-through-kabel": "Cable Pull-Through",
    "sumo-kreuzheben": "Sumo Deadlift",
    "sumo-kniebeuge": "Dumbbell Sumo Squat",
    "kettlebell-swings": "Kettlebell Swings",
    "donkey-kicks": "Donkey Kicks",
    "rueckwaertige-ausfallschritte": "Reverse Lunges",
    # Calves
    "wadenheben-stehend": "Standing Calf Raise (Machine)",
    "wadenheben-sitzend": "Seated Calf Raise (Machine)",
    "wadenheben-beinpresse": "Leg Press Calf Raise",
    "wadenheben-multipresse": "Smith Machine Calf Raise",
    "wadenheben-einbeinig": "Single-Leg Dumbbell Calf Raise",
    "seilspringen": "Jump Rope",
    # Abs
    "crunches": "Crunches",
    "kabelcrunches": "Kneeling Cable Crunch",
    "bauchmaschine": "Ab Crunch Machine",
    "reverse-crunches": "Reverse Crunches",
    "fahrrad-crunches": "Bicycle Crunches",
    "sit-ups": "Sit-ups",
    "beinheben-haengend": "Hanging Leg Raise",
    "knieheben-haengend": "Hanging Knee Raise",
    "knieheben-dipstation": "Captain's Chair Knee Raise",
    "beinheben-liegend": "Lying Leg Raise",
    "plank": "Plank",
    "seitstuetz": "Side Plank",
    "hollow-hold": "Hollow Body Hold",
    "russian-twists": "Russian Twists",
    "bauchroller": "Ab Wheel Rollout",
    "mountain-climbers": "Mountain Climbers",
    "holzhacker-kabel": "Cable Woodchopper",
    "pallof-press": "Pallof Press",
    "dead-bug": "Dead Bug",
    "v-ups": "V-Ups",
}
"""English name of every built-in exercise by slug (the table stores the German name)."""


@dataclass(frozen=True, slots=True)
class SeedExercise:
    """One built-in exercise.

    Attributes:
        slug: Stable key.
        name: German name (stored in the table).
        name_en: English name (kept in code, see :data:`ENGLISH_NAMES`).
    """

    slug: str
    name: str
    name_en: str
    primary: MuscleGroup
    secondary: tuple[MuscleGroup, ...]
    equipment: Equipment
    kind: ExerciseKind = "weight_reps"

    def name_in(self, language: Language) -> str:
        """Return the name in ``language``."""
        return self.name if language == "de" else self.name_en


def _e(
    slug: str,
    name: str,
    primary: MuscleGroup,
    secondary: tuple[MuscleGroup, ...],
    equipment: Equipment,
    kind: ExerciseKind = "weight_reps",
) -> SeedExercise:
    return SeedExercise(slug, name, ENGLISH_NAMES[slug], primary, secondary, equipment, kind)


SEED_EXERCISES: Final[tuple[SeedExercise, ...]] = (
    # Brust
    _e("bankdruecken", "Bankdrücken", "chest", ("triceps", "shoulders"), "barbell"),
    _e("bankdruecken-kurzhantel", "Bankdrücken Kurzhantel", "chest", ("triceps", "shoulders"), "dumbbell"),
    _e("schraegbankdruecken", "Schrägbankdrücken", "chest", ("shoulders", "triceps"), "barbell"),
    _e(
        "schraegbankdruecken-kurzhantel",
        "Schrägbankdrücken Kurzhantel",
        "chest",
        ("shoulders", "triceps"),
        "dumbbell",
    ),
    _e("negativbankdruecken", "Negativbankdrücken", "chest", ("triceps", "shoulders"), "barbell"),
    _e(
        "negativbankdruecken-kurzhantel",
        "Negativbankdrücken Kurzhantel",
        "chest",
        ("triceps", "shoulders"),
        "dumbbell",
    ),
    _e(
        "bankdruecken-multipresse",
        "Bankdrücken an der Multipresse",
        "chest",
        ("triceps", "shoulders"),
        "smith_machine",
    ),
    _e(
        "schraegbankdruecken-multipresse",
        "Schrägbankdrücken an der Multipresse",
        "chest",
        ("shoulders", "triceps"),
        "smith_machine",
    ),
    _e("brustpresse-maschine", "Brustpresse (Maschine)", "chest", ("triceps", "shoulders"), "machine"),
    _e(
        "schraege-brustpresse-maschine",
        "Schräge Brustpresse (Maschine)",
        "chest",
        ("shoulders", "triceps"),
        "machine",
    ),
    _e("butterfly-maschine", "Butterfly (Maschine)", "chest", ("shoulders",), "machine"),
    _e("fliegende-kurzhantel", "Fliegende Kurzhantel", "chest", ("shoulders",), "dumbbell"),
    _e(
        "schraegbank-fliegende-kurzhantel",
        "Schrägbank-Fliegende Kurzhantel",
        "chest",
        ("shoulders",),
        "dumbbell",
    ),
    _e("cable-crossover", "Cable Crossover (Kabelzug)", "chest", ("shoulders",), "cable"),
    _e("kabelzug-fliegende-von-unten", "Kabelzug-Fliegende von unten", "chest", ("shoulders",), "cable"),
    _e("kabelzug-brustpresse", "Brustpresse am Kabel", "chest", ("triceps", "shoulders"), "cable"),
    _e("liegestuetze", "Liegestütze", "chest", ("triceps", "shoulders", "abs"), "bodyweight", "reps"),
    _e("dips-brust", "Dips (Brust)", "chest", ("triceps", "shoulders"), "bodyweight"),
    _e("pullover-kurzhantel", "Pullover Kurzhantel", "chest", ("back", "triceps"), "dumbbell"),
    _e("landmine-press", "Landmine Press", "chest", ("shoulders", "triceps"), "barbell"),
    # Rücken
    _e("klimmzuege", "Klimmzüge", "back", ("biceps", "upper_back", "forearms"), "bodyweight"),
    _e(
        "klimmzuege-untergriff",
        "Klimmzüge Untergriff (Chin-ups)",
        "back",
        ("biceps", "forearms"),
        "bodyweight",
    ),
    _e("klimmzuege-maschine", "Klimmzüge an der Maschine (unterstützt)", "back", ("biceps",), "machine"),
    _e("latziehen", "Latziehen", "back", ("biceps", "forearms"), "cable"),
    _e("latziehen-eng", "Latziehen eng (V-Griff)", "back", ("biceps",), "cable"),
    _e("latziehen-untergriff", "Latziehen Untergriff", "back", ("biceps",), "cable"),
    _e("latziehen-einarmig", "Latziehen einarmig", "back", ("biceps",), "cable"),
    _e("latziehen-maschine", "Latziehen an der Maschine", "back", ("biceps",), "machine"),
    _e("rudern-kabel", "Rudern am Kabel (sitzend)", "back", ("upper_back", "rear_delts", "biceps"), "cable"),
    _e(
        "rudern-kabel-breit", "Rudern am Kabel breit", "upper_back", ("rear_delts", "back", "biceps"), "cable"
    ),
    _e(
        "langhantelrudern",
        "Langhantelrudern vorgebeugt",
        "upper_back",
        ("back", "rear_delts", "biceps", "lower_back"),
        "barbell",
    ),
    _e(
        "pendlay-rudern",
        "Pendlay-Rudern",
        "upper_back",
        ("back", "rear_delts", "biceps", "lower_back"),
        "barbell",
    ),
    _e(
        "kurzhantelrudern-einarmig",
        "Kurzhantelrudern einarmig",
        "back",
        ("upper_back", "rear_delts", "biceps"),
        "dumbbell",
    ),
    _e(
        "brustgestuetztes-rudern",
        "Brustgestütztes Rudern Kurzhantel",
        "upper_back",
        ("rear_delts", "back", "biceps"),
        "dumbbell",
    ),
    _e("t-bar-rudern", "T-Bar-Rudern", "upper_back", ("back", "rear_delts", "biceps"), "barbell"),
    _e(
        "rudern-maschine", "Rudern an der Maschine", "upper_back", ("back", "rear_delts", "biceps"), "machine"
    ),
    _e(
        "rudern-multipresse",
        "Rudern an der Multipresse",
        "upper_back",
        ("back", "rear_delts", "biceps"),
        "smith_machine",
    ),
    _e(
        "rudern-im-hang",
        "Rudern im Hang (Australian Pull-ups)",
        "upper_back",
        ("back", "rear_delts", "biceps"),
        "bodyweight",
        "reps",
    ),
    _e("ueberzuege-kabel", "Überzüge am Kabel (Straight-Arm Pulldown)", "back", ("triceps",), "cable"),
    _e(
        "kreuzheben",
        "Kreuzheben",
        "lower_back",
        ("glutes", "hamstrings", "quads", "upper_back", "forearms"),
        "barbell",
    ),
    _e(
        "rack-pulls",
        "Rack Pulls (Teilkreuzheben)",
        "upper_back",
        ("lower_back", "glutes", "hamstrings", "forearms"),
        "barbell",
    ),
    _e(
        "hyperextensions",
        "Hyperextensions (Rückenstrecker)",
        "lower_back",
        ("glutes", "hamstrings"),
        "bodyweight",
    ),
    _e("rueckenstrecker-maschine", "Rückenstrecker (Maschine)", "lower_back", ("glutes",), "machine"),
    _e("shrugs-langhantel", "Shrugs Langhantel (Schulterheben)", "upper_back", ("forearms",), "barbell"),
    _e("shrugs-kurzhantel", "Shrugs Kurzhantel (Schulterheben)", "upper_back", ("forearms",), "dumbbell"),
    _e("rudergeraet", "Rudergerät", "upper_back", ("back", "quads", "biceps"), "machine", "distance"),
    # Schultern
    _e(
        "schulterdruecken-langhantel",
        "Schulterdrücken Langhantel (Military Press)",
        "shoulders",
        ("side_delts", "triceps"),
        "barbell",
    ),
    _e(
        "schulterdruecken-kurzhantel",
        "Schulterdrücken Kurzhantel",
        "shoulders",
        ("side_delts", "triceps"),
        "dumbbell",
    ),
    _e(
        "schulterdruecken-maschine",
        "Schulterdrücken an der Maschine",
        "shoulders",
        ("side_delts", "triceps"),
        "machine",
    ),
    _e(
        "schulterdruecken-multipresse",
        "Schulterdrücken an der Multipresse",
        "shoulders",
        ("side_delts", "triceps"),
        "smith_machine",
    ),
    _e("arnold-press", "Arnold Press", "shoulders", ("side_delts", "triceps"), "dumbbell"),
    _e("push-press", "Push Press", "shoulders", ("side_delts", "triceps", "quads"), "barbell"),
    _e("seitheben-kurzhantel", "Seitheben Kurzhantel", "side_delts", (), "dumbbell"),
    _e("seitheben-kabel", "Seitheben am Kabel", "side_delts", (), "cable"),
    _e("seitheben-maschine", "Seitheben an der Maschine", "side_delts", (), "machine"),
    _e("frontheben-kurzhantel", "Frontheben Kurzhantel", "shoulders", ("chest",), "dumbbell"),
    _e("frontheben-scheibe", "Frontheben mit Hantelscheibe", "shoulders", ("chest",), "other"),
    _e("frontheben-kabel", "Frontheben am Kabel", "shoulders", ("chest",), "cable"),
    _e(
        "reverse-butterfly-maschine", "Reverse Butterfly (Maschine)", "rear_delts", ("upper_back",), "machine"
    ),
    _e(
        "vorgebeugtes-seitheben",
        "Vorgebeugtes Seitheben Kurzhantel",
        "rear_delts",
        ("upper_back",),
        "dumbbell",
    ),
    _e("reverse-fliegende-kabel", "Reverse Fliegende am Kabel", "rear_delts", ("upper_back",), "cable"),
    _e("face-pulls", "Face Pulls", "rear_delts", ("upper_back", "side_delts"), "cable"),
    _e("aufrechtes-rudern", "Aufrechtes Rudern", "side_delts", ("upper_back", "biceps"), "barbell"),
    _e(
        "aufrechtes-rudern-kabel",
        "Aufrechtes Rudern am Kabel",
        "side_delts",
        ("upper_back", "biceps"),
        "cable",
    ),
    _e("pike-liegestuetze", "Pike-Liegestütze", "shoulders", ("triceps", "side_delts"), "bodyweight", "reps"),
    _e("battle-ropes", "Battle Ropes", "shoulders", ("forearms", "abs"), "other", "time"),
    # Bizeps
    _e("bizepscurls-langhantel", "Bizepscurls Langhantel", "biceps", ("forearms",), "barbell"),
    _e("bizepscurls-kurzhantel", "Bizepscurls Kurzhantel", "biceps", ("forearms",), "dumbbell"),
    _e("sz-curls", "SZ-Curls", "biceps", ("forearms",), "ez_bar"),
    _e("hammercurls", "Hammercurls", "biceps", ("forearms",), "dumbbell"),
    _e("hammercurls-seil", "Hammercurls am Kabel (Seil)", "biceps", ("forearms",), "cable"),
    _e("konzentrationscurls", "Konzentrationscurls", "biceps", (), "dumbbell"),
    _e("scottcurls", "Scottcurls (Preacher Curls)", "biceps", (), "ez_bar"),
    _e("bizepscurls-maschine", "Bizepscurls an der Maschine", "biceps", (), "machine"),
    _e("bizepscurls-kabel", "Bizepscurls am Kabel", "biceps", ("forearms",), "cable"),
    _e("schraegbank-curls", "Schrägbank-Curls Kurzhantel", "biceps", (), "dumbbell"),
    _e("spider-curls", "Spider Curls", "biceps", (), "dumbbell"),
    _e("bayesian-curls", "Bayesian Curls (Kabel)", "biceps", (), "cable"),
    _e("drag-curls", "Drag Curls", "biceps", ("forearms",), "barbell"),
    # Trizeps
    _e("trizepsdruecken-kabel", "Trizepsdrücken am Kabel", "triceps", (), "cable"),
    _e("trizepsdruecken-seil", "Trizepsdrücken am Seil", "triceps", (), "cable"),
    _e("trizepsdruecken-einarmig", "Trizepsdrücken einarmig am Kabel", "triceps", (), "cable"),
    _e("ueberkopf-trizepsstrecken-kabel", "Überkopf-Trizepsstrecken am Kabel", "triceps", (), "cable"),
    _e(
        "ueberkopf-trizepsdruecken-kurzhantel",
        "Überkopf-Trizepsdrücken Kurzhantel",
        "triceps",
        (),
        "dumbbell",
    ),
    _e("french-press", "French Press (Stirndrücken)", "triceps", (), "ez_bar"),
    _e("french-press-kurzhantel", "French Press Kurzhantel", "triceps", (), "dumbbell"),
    _e("trizeps-kickbacks", "Trizeps-Kickbacks", "triceps", (), "dumbbell"),
    _e("barrendips", "Barrendips (Trizeps)", "triceps", ("chest", "shoulders"), "bodyweight"),
    _e("bankdips", "Bankdips", "triceps", ("chest", "shoulders"), "bodyweight", "reps"),
    _e("dip-maschine", "Dip-Maschine", "triceps", ("chest",), "machine"),
    _e("trizepsstrecken-maschine", "Trizepsstrecken an der Maschine", "triceps", (), "machine"),
    _e("enges-bankdruecken", "Enges Bankdrücken", "triceps", ("chest", "shoulders"), "barbell"),
    _e(
        "diamant-liegestuetze", "Diamant-Liegestütze", "triceps", ("chest", "shoulders"), "bodyweight", "reps"
    ),
    _e("jm-press", "JM Press", "triceps", ("chest",), "barbell"),
    # Unterarme
    _e("handgelenkcurls", "Handgelenkcurls", "forearms", (), "barbell"),
    _e("reverse-handgelenkcurls", "Reverse Handgelenkcurls", "forearms", (), "barbell"),
    _e("reverse-curls", "Reverse Curls (Obergriff)", "forearms", ("biceps",), "ez_bar"),
    _e(
        "farmers-walk",
        "Farmer's Walk",
        "forearms",
        ("upper_back", "shoulders", "abs"),
        "dumbbell",
        "distance",
    ),
    _e("dead-hang", "Hängen an der Stange (Dead Hang)", "forearms", ("back",), "bodyweight", "time"),
    _e("unterarmroller", "Unterarmroller (Wrist Roller)", "forearms", (), "other"),
    # Quadrizeps
    _e("kniebeuge", "Kniebeuge", "quads", ("glutes", "adductors", "lower_back"), "barbell"),
    _e("frontkniebeuge", "Frontkniebeuge", "quads", ("glutes", "abs", "upper_back"), "barbell"),
    _e(
        "kniebeuge-multipresse",
        "Kniebeuge an der Multipresse",
        "quads",
        ("glutes", "hamstrings"),
        "smith_machine",
    ),
    _e("goblet-squat", "Goblet Squat", "quads", ("glutes",), "dumbbell"),
    _e(
        "kniebeuge-ohne-gewicht",
        "Kniebeuge ohne Gewicht (Air Squats)",
        "quads",
        ("glutes",),
        "bodyweight",
        "reps",
    ),
    _e("beinpresse", "Beinpresse", "quads", ("glutes", "hamstrings"), "machine"),
    _e("beinpresse-horizontal", "Horizontale Beinpresse", "quads", ("glutes", "hamstrings"), "machine"),
    _e("hackenschmidt-kniebeuge", "Hackenschmidt-Kniebeuge (Hack Squat)", "quads", ("glutes",), "machine"),
    _e("pendel-kniebeuge", "Pendel-Kniebeuge (Maschine)", "quads", ("glutes",), "machine"),
    _e("beinstrecker", "Beinstrecker (Maschine)", "quads", (), "machine"),
    _e(
        "ausfallschritte-kurzhantel",
        "Ausfallschritte Kurzhantel",
        "quads",
        ("glutes", "hamstrings"),
        "dumbbell",
    ),
    _e(
        "ausfallschritte-langhantel",
        "Ausfallschritte Langhantel",
        "quads",
        ("glutes", "hamstrings"),
        "barbell",
    ),
    _e("gehende-ausfallschritte", "Gehende Ausfallschritte", "quads", ("glutes", "hamstrings"), "dumbbell"),
    _e(
        "bulgarische-kniebeuge",
        "Bulgarische Kniebeuge (Split Squat)",
        "quads",
        ("glutes", "hamstrings"),
        "dumbbell",
    ),
    _e("step-ups", "Step-ups Kurzhantel", "quads", ("glutes",), "dumbbell"),
    _e("sissy-squat", "Sissy Squat", "quads", (), "bodyweight", "reps"),
    _e("wandsitzen", "Wandsitzen (Wall Sit)", "quads", ("glutes",), "bodyweight", "time"),
    _e("adduktoren-maschine", "Adduktorenmaschine", "adductors", (), "machine"),
    _e("box-jumps", "Box Jumps", "quads", ("glutes", "calves"), "bodyweight", "reps"),
    _e("thruster", "Thruster", "quads", ("shoulders", "glutes", "triceps"), "barbell"),
    _e("umsetzen", "Umsetzen (Power Clean)", "quads", ("glutes", "upper_back", "shoulders"), "barbell"),
    _e(
        "schlitten-schieben",
        "Schlitten schieben (Sled Push)",
        "quads",
        ("glutes", "calves"),
        "other",
        "distance",
    ),
    _e("burpees", "Burpees", "quads", ("chest", "shoulders", "abs"), "bodyweight", "reps"),
    # Beinbizeps
    _e(
        "rumaenisches-kreuzheben",
        "Rumänisches Kreuzheben",
        "hamstrings",
        ("glutes", "lower_back", "adductors"),
        "barbell",
    ),
    _e(
        "rumaenisches-kreuzheben-kurzhantel",
        "Rumänisches Kreuzheben Kurzhantel",
        "hamstrings",
        ("glutes", "lower_back", "adductors"),
        "dumbbell",
    ),
    _e(
        "einbeiniges-rumaenisches-kreuzheben",
        "Einbeiniges Rumänisches Kreuzheben",
        "hamstrings",
        ("glutes",),
        "dumbbell",
    ),
    _e(
        "kreuzheben-gestreckte-beine",
        "Kreuzheben mit gestreckten Beinen",
        "hamstrings",
        ("glutes", "lower_back"),
        "barbell",
    ),
    _e("beinbeuger-liegend", "Beinbeuger liegend (Maschine)", "hamstrings", ("calves",), "machine"),
    _e("beinbeuger-sitzend", "Beinbeuger sitzend (Maschine)", "hamstrings", (), "machine"),
    _e("beinbeuger-stehend", "Beinbeuger stehend (Maschine)", "hamstrings", (), "machine"),
    _e("good-mornings", "Good Mornings", "hamstrings", ("lower_back", "glutes"), "barbell"),
    _e("nordic-curls", "Nordic Curls", "hamstrings", (), "bodyweight", "reps"),
    _e("glute-ham-raise", "Glute-Ham-Raise", "hamstrings", ("glutes",), "bodyweight", "reps"),
    # Gesäß
    _e("hip-thrust", "Hip Thrust", "glutes", ("hamstrings",), "barbell"),
    _e("hip-thrust-maschine", "Hip Thrust an der Maschine", "glutes", ("hamstrings",), "machine"),
    _e("glute-bridge", "Glute Bridge (Beckenheben)", "glutes", ("hamstrings",), "bodyweight", "reps"),
    _e("abduktoren-maschine", "Abduktorenmaschine", "glutes", (), "machine"),
    _e("kickbacks-kabel", "Gesäß-Kickbacks am Kabel", "glutes", ("hamstrings",), "cable"),
    _e("pull-through-kabel", "Pull-Through am Kabel", "glutes", ("hamstrings",), "cable"),
    _e(
        "sumo-kreuzheben",
        "Sumo-Kreuzheben",
        "glutes",
        ("adductors", "quads", "hamstrings", "lower_back"),
        "barbell",
    ),
    _e("sumo-kniebeuge", "Sumo-Kniebeuge Kurzhantel", "glutes", ("adductors", "quads"), "dumbbell"),
    _e("kettlebell-swings", "Kettlebell Swings", "glutes", ("hamstrings", "lower_back"), "kettlebell"),
    _e("donkey-kicks", "Donkey Kicks", "glutes", ("hamstrings",), "bodyweight", "reps"),
    _e(
        "rueckwaertige-ausfallschritte",
        "Rückwärtige Ausfallschritte",
        "glutes",
        ("quads", "hamstrings"),
        "dumbbell",
    ),
    # Waden
    _e("wadenheben-stehend", "Wadenheben stehend (Maschine)", "calves", (), "machine"),
    _e("wadenheben-sitzend", "Wadenheben sitzend (Maschine)", "calves", (), "machine"),
    _e("wadenheben-beinpresse", "Wadenheben an der Beinpresse", "calves", (), "machine"),
    _e("wadenheben-multipresse", "Wadenheben an der Multipresse", "calves", (), "smith_machine"),
    _e("wadenheben-einbeinig", "Wadenheben einbeinig Kurzhantel", "calves", (), "dumbbell"),
    _e("seilspringen", "Seilspringen", "calves", ("shoulders",), "other", "time"),
    # Bauch
    _e("crunches", "Crunches", "abs", (), "bodyweight", "reps"),
    _e("kabelcrunches", "Kabel-Crunches (kniend)", "abs", (), "cable"),
    _e("bauchmaschine", "Bauchmaschine (Crunch-Maschine)", "abs", (), "machine"),
    _e("reverse-crunches", "Reverse Crunches", "abs", (), "bodyweight", "reps"),
    _e("fahrrad-crunches", "Fahrrad-Crunches", "abs", (), "bodyweight", "reps"),
    _e("sit-ups", "Sit-ups", "abs", (), "bodyweight", "reps"),
    _e("beinheben-haengend", "Beinheben hängend", "abs", ("forearms",), "bodyweight", "reps"),
    _e("knieheben-haengend", "Knieheben hängend", "abs", ("forearms",), "bodyweight", "reps"),
    _e("knieheben-dipstation", "Knieheben an der Dip-Station", "abs", (), "bodyweight", "reps"),
    _e("beinheben-liegend", "Beinheben liegend", "abs", (), "bodyweight", "reps"),
    _e("plank", "Plank (Unterarmstütz)", "abs", ("shoulders",), "bodyweight", "time"),
    _e("seitstuetz", "Seitstütz (Side Plank)", "abs", (), "bodyweight", "time"),
    _e("hollow-hold", "Hollow Body Hold", "abs", (), "bodyweight", "time"),
    _e("russian-twists", "Russian Twists", "abs", (), "bodyweight", "reps"),
    _e("bauchroller", "Bauchroller (Ab Wheel)", "abs", ("shoulders", "lower_back"), "other", "reps"),
    _e("mountain-climbers", "Mountain Climbers", "abs", ("shoulders", "quads"), "bodyweight", "reps"),
    _e("holzhacker-kabel", "Holzhacker am Kabel (Woodchopper)", "abs", ("shoulders",), "cable"),
    _e("pallof-press", "Pallof Press", "abs", (), "cable"),
    _e("dead-bug", "Dead Bug", "abs", (), "bodyweight", "reps"),
    _e("v-ups", "V-Ups", "abs", (), "bodyweight", "reps"),
)
"""The built-in library (slugs, German and English names are unique)."""


async def seed_exercises(session: AsyncSession) -> int:
    """Insert or update the built-in exercises (by ``slug``); custom exercises stay untouched.

    Args:
        session: Session of the caller's unit of work (the caller commits).

    Returns:
        Number of built-in exercises in the library.
    """
    rows = [
        {
            "id": new_id(),
            "slug": item.slug,
            "name": item.name,
            "primary_group": item.primary,
            "secondary_groups": list(item.secondary),
            "equipment": item.equipment,
            "kind": item.kind,
            "custom": False,
        }
        for item in SEED_EXERCISES
    ]
    statement = insert(ExercisesExercise).values(rows)
    statement = statement.on_conflict_do_update(
        index_elements=[ExercisesExercise.slug],
        set_={
            "name": statement.excluded.name,
            "primary_group": statement.excluded.primary_group,
            "secondary_groups": statement.excluded.secondary_groups,
            "equipment": statement.excluded.equipment,
            "kind": statement.excluded.kind,
        },
    )
    await session.execute(statement)
    return len(rows)
