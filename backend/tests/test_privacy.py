import pytest

from app.services.privacy import Redactor, fold, names_from_email

R = Redactor(names=["Bulgariu Claudiu"])


@pytest.mark.parametrize(
    "text",
    ["Bulgariu Claudiu", "BULGARIU CLAUDIU", "claudiu bulgariu", "Bulgăriu Claudiu", "consultat de Dr. X, pacient Bulgariu,", "BULGARIU"],
)
def test_the_name_is_removed_in_any_spelling(text):
    cleaned = R.clean(text)
    assert "ulgar" not in fold(cleaned) and "laudiu" not in fold(cleaned)
    assert "[NUME]" in cleaned


def test_names_inside_other_words_are_left_alone():
    assert R.clean("Claudiusiana") == "Claudiusiana"  # whole words only


def test_lab_values_ranges_and_dates_are_kept():
    lines = [
        "LDH (LACTAT DEHIDROGENAZA) ² 185 U/L <225",
        "BILIRUBINA TOTALA 0.511 mg/dL <1.4",
        "COLESTEROL TOTAL 196 mg/dL [120 - 200]",
        "Data - ora recoltare: 02.04.2026 - 09:17",
        "ASPARTATAMINOTRANSFERAZA (GOT/AST/TGO) 25.4 U/L [10 - 50]",
        "Pg. 3 / 8 FO-LAB-7.4-01 Editia din 02.03.2026 Emis la 03.04.2026 14:19",
    ]
    text = "\n".join(lines)
    assert R.clean(text) == text


def test_identifiers_are_replaced():
    assert R.clean("ID 1800101123456 ok") == "ID [CNP] ok"
    assert R.clean("cod 34722442") == "cod [COD]"
    assert R.clean("mail ion.popescu@gmail.com") == "mail [EMAIL]"
    for phone in ["0722 123 456", "0722123456", "+40722123456", "0722.123.456", "0722-123-456"]:
        assert R.clean(f"suna {phone}.") == "suna [TELEFON]."


def test_header_lines_about_the_person_are_dropped_whole():
    text = "\n".join(
        ["Pacient: Ion", "CNP: 1800101123456", "Data nașterii: 01.01.1980", "Sex: M", "Adresa: Str. X 1",
         "Telefon: 0722123456", "Nr. proba 12345", "LDH 185 U/L <225"]
    )
    assert R.clean(text) == "LDH 185 U/L <225"
    assert R.clean("Sexualitate normala") == "Sexualitate normala"  # only the label, not any word
    assert R.clean("Numele analizei: LDH") == "Numele analizei: LDH"


def test_extra_terms_such_as_an_address():
    r = Redactor(names=["Ion Popescu"], terms=["Strada Mare 5"])
    assert r.clean("locuieste pe strada mare 5, Cluj") == "locuieste pe [NUME], Cluj"


def test_messages_are_copied_and_the_system_prompt_is_kept():
    original = [
        {"role": "system", "content": "Ești asistentul. Exemplu: Bulgariu"},
        {"role": "user", "content": "Sunt Claudiu"},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "f", "arguments": {}}}]},
        {"role": "tool", "tool_name": "f", "content": "Bulgariu Claudiu LDH 185 U/L"},
    ]
    cleaned = R.clean_messages(original)
    assert cleaned[0]["content"] == original[0]["content"]
    assert cleaned[1]["content"] == "Sunt [NUME]" and cleaned[3]["content"] == "[NUME] LDH 185 U/L"  # the whole name counts once
    assert original[1]["content"] == "Sunt Claudiu"  # the agent's own copy is untouched
    assert cleaned[2]["tool_calls"] == original[2]["tool_calls"]


def test_name_hints_from_the_account_email():
    assert names_from_email("claudiu.bulgariu@gmail.com") == ["claudiu", "bulgariu"]
    assert names_from_email("a.b@x.io") == []
    assert Redactor(names=[]).has_identity is False and R.has_identity is True


def test_doctor_names_are_removed_only_when_asked():
    text = "Trimitator: Dr. Covali Angela\nMedic: Tudor Ecaterina\nDr. Ionescu\nLDH 185 U/L <225\nValidat de Dr. X"
    assert Redactor(names=["Ion Popescu"]).clean(text) == text  # default: kept
    r = Redactor(names=["Ion Popescu"], drop_doctors=True)
    assert r.clean(text) == "LDH 185 U/L <225\n"
    assert r.clean('[{"nume": "Amox", "medic": "Dr. Ionescu", "doza": "1"}]') == '[{"nume": "Amox", "medic": null, "doza": "1"}]'
    assert r.clean("Medicamentul a fost bun") == "Medicamentul a fost bun"  # a label, not the start of a word


def test_the_note_for_the_model_says_data_was_removed_not_missing():
    on = Redactor(names=["Ion Popescu"], drop_doctors=True).note_for_the_model
    off = Redactor(names=["Ion Popescu"]).note_for_the_model
    assert "eliminate intenționat" in off and "nu spune că lipsesc" in off
    assert "medicilor" in on and "medicilor" not in off
