"""Sample Schulmanager answers, built from the field names two community
projects document (rwunsch/schulmanager-online-hass,
MrIcemanLE/Schulmanager-homeassistant). Not captured from a real account: when
one is available, replace these with real (anonymised) answers.

The week is Monday 2026-09-14 to Friday 2026-09-18; "today" in the tests is
Friday 2026-09-11.
"""

STUDENT_LENA = {
    "id": 4711,
    "firstname": "Lena",
    "lastname": "Beispiel",
    "sex": "female",
    "classId": 301,
    "class": {"id": 301, "name": "7b"},
}
STUDENT_HUGO = {
    "id": 4712,
    "firstname": "Hugo",
    "lastname": "Beispiel",
    "classId": 205,
    "class": {"id": 205, "name": "5a"},
}

LOGIN_PARENT = {
    "jwt": "header.payload.signature",
    "user": {
        "id": 900,
        "email": "parent@example.test",
        "institutionId": 77,
        "associatedParents": [{"student": STUDENT_LENA}, {"student": STUDENT_HUGO}],
    },
}

HOMEWORK = [
    {
        "id": 1001,
        "subject": "Mathematik",
        "homework": "<p>S. 42 Nr. 3a-d</p>",
        "date": "2026-09-14",
        "teacher": "Schmidt",
        "completed": False,
    },
    {
        "id": 1002,
        "subject": "Englisch",
        "homework": "Vokabeln Unit 2 lernen, Video: https://example.test/video.",
        "date": "2026-09-15",
        "teacher": "Meyer",
        "completed": False,
    },
    {
        # Far outside the synced window: must be ignored.
        "id": 990,
        "subject": "Deutsch",
        "homework": "Altes Gedicht",
        "date": "2026-05-04",
        "teacher": "Wagner",
        "completed": True,
    },
]

CLASS_HOURS = [
    {
        "id": 1,
        "number": "1",
        "from": "08:00:00",
        "until": "08:45:00",
        "fromByDay": ["", "", "", "", "", "", ""],
        "untilByDay": ["", "", "", "", "", "", ""],
    },
    {
        "id": 2,
        "number": "2",
        "from": "08:50:00",
        "until": "09:35:00",
        # Tuesday (index 2, Sunday first) starts later at this school.
        "fromByDay": ["", "", "09:00:00", "", "", "", ""],
        "untilByDay": ["", "", "09:45:00", "", "", "", ""],
    },
]


def _lesson(subject: str, abbreviation: str, room: str, teacher: str) -> dict:
    return {
        "room": {"id": 5, "name": room},
        "subject": {"id": 12, "abbreviation": abbreviation, "name": subject},
        "teachers": [{"id": 8, "abbreviation": teacher[:3].upper(), "lastname": teacher}],
        "subjectLabel": abbreviation,
        "lessonId": 55,
        "courseId": 66,
    }


LESSONS = [
    {
        "date": "2026-09-14",
        "classHour": {"id": 1, "number": "1"},
        "type": "regularLesson",
        "actualLesson": _lesson("Mathematik", "M", "R101", "Schmidt"),
    },
    {
        "date": "2026-09-14",
        "classHour": {"id": 2, "number": "2"},
        "type": "cancelledLesson",
        "isCancelled": True,
        "comment": None,
        "originalLessons": [_lesson("Englisch", "E", "R102", "Meyer")],
    },
    {
        "date": "2026-09-15",
        "classHour": {"id": 2, "number": "2"},
        "type": "changedLesson",
        "isSubstitution": True,
        "actualLesson": {**_lesson("Deutsch", "D", "R201", "Wagner"), "substitutionId": 9},
        "originalLessons": [_lesson("Deutsch", "D", "R103", "Wagner")],
    },
    {
        "date": "2026-09-16",
        "classHour": {"id": 1, "number": "1"},
        "type": "event",
        "event": {"text": "Wandertag", "teachers": [], "classes": [], "rooms": []},
    },
]

SUBJECTS = [
    {"id": 12, "name": "Mathematik", "abbreviation": "M"},
    {"id": 13, "name": "Englisch", "abbreviation": "E"},
]

GRADES = {
    "courses": [
        {"id": 66, "subjectId": 12, "name": "M 7b"},
        {"id": 67, "subjectId": 13, "name": "E 7b"},
    ],
    "gradingEvents": [
        {
            "courseId": 66,
            "date": "2026-09-10",
            "topic": "Bruchrechnung",
            "grades": [{"value": "2-", "isRepeatExam": False}],
        }
    ],
    "indiviualGrades": [
        {"courseId": 67, "value": "1", "date": "2026-09-09", "topic": "Vokabeltest"},
        # Not a grade: must be skipped.
        {"courseId": 67, "value": "fehlt", "date": "2026-09-08", "topic": "Abfrage"},
    ],
    "finalGrades": [{"courseId": 66, "value": "2"}],
}


def results(*datas, statuses=None) -> dict:
    """An /api/calls answer: one result per request, in order."""
    statuses = statuses or [200] * len(datas)
    return {
        "results": [{"status": s, "data": d} for s, d in zip(statuses, datas, strict=True)],
        "systemStatusMessages": [],
    }
