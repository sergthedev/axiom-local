"""CSV probing proposes a schema and never guesses an ambiguous one (ADR 0013)."""

from __future__ import annotations

from pathlib import Path

import pytest

from axiom.errors import InputError
from axiom_studio.csvprobe import probe_file

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "synthetic_regions.csv"


def write(tmp_path: Path, text: str | bytes, name: str = "d.csv") -> str:
    p = tmp_path / name
    p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return str(p)


def kinds(proposal: dict) -> dict[str, str]:
    return {c["name"]: c["proposed_kind"] for c in proposal["columns"]}


def test_example_dataset_is_proposed_without_questions() -> None:
    proposal = probe_file(str(EXAMPLE))
    assert (proposal["delimiter"], proposal["decimal"], proposal["needs_choice"]) == (",", ".", [])
    assert kinds(proposal)["gdp_per_capita"] == "numeric"
    assert kinds(proposal)["macro_region"] == "text"
    assert proposal["sample_records"] == 150 and not proposal["sample_truncated"]


def test_turkish_decimal_comma_with_semicolon(tmp_path: Path) -> None:
    path = write(tmp_path, "il;gelir;oran\nAnkara;1234,5;0,25\nİzmir;2000,75;0,5\n")
    proposal = probe_file(path)
    assert (proposal["delimiter"], proposal["decimal"]) == (";", ",")
    assert kinds(proposal) == {"il": "text", "gelir": "numeric", "oran": "numeric"}


def test_mixed_decimal_marks_are_never_guessed(tmp_path: Path) -> None:
    path = write(tmp_path, "a;b\n1,5;2.5\n3,5;4.5\n")
    proposal = probe_file(path)
    assert proposal["decimal"] is None and "decimal" in proposal["needs_choice"]
    assert any(n["code"] == "ambiguous_decimal" for n in proposal["notes"])
    assert all(c["proposed_kind"] == "text" for c in proposal["columns"])  # nothing assumed numeric
    assert any(c["caution"] == "kind_depends_on_decimal" for c in proposal["columns"])


def test_integer_only_semicolon_file_needs_an_explicit_decimal_choice(tmp_path: Path) -> None:
    proposal = probe_file(write(tmp_path, "a;b\n1;2\n3;4\n"))
    assert proposal["decimal"] is None and proposal["needs_choice"] == ["decimal"]


def test_ambiguous_delimiter_is_left_to_the_person(tmp_path: Path) -> None:
    proposal = probe_file(write(tmp_path, "a,b;c\n1,2;3\n4,5;6\n"))
    # a comma file has 3 fields, a semicolon file has 2: both parse consistently
    assert proposal["delimiter"] is None and "delimiter" in proposal["needs_choice"]


def test_bom_is_reported_and_utf8_sig_proposed(tmp_path: Path) -> None:
    proposal = probe_file(write(tmp_path, b"\xef\xbb\xbfa,b\n1,2\n3,4\n"))
    assert proposal["encoding"] == "utf-8-sig" and proposal["bom"] is True
    assert proposal["columns"][0]["name"] == "a"


def test_identifier_like_numbers_are_proposed_as_text(tmp_path: Path) -> None:
    proposal = probe_file(
        write(tmp_path, "id,code,x\n007,123456789012,1.5\n008,123456789013,2.5\n")
    )
    assert kinds(proposal) == {"id": "text", "code": "text", "x": "numeric"}
    assert {c["name"]: c["caution"] for c in proposal["columns"]}[
        "id"
    ] == "leading_zeros_identifier_like"


def test_thousands_separators_are_flagged_not_converted(tmp_path: Path) -> None:
    proposal = probe_file(write(tmp_path, "a;b\n1.234,56;2,5\n7.891,25;3,5\n"))
    assert any(n["code"] == "thousands_separators_unsupported" for n in proposal["notes"])
    assert kinds(proposal)["a"] == "text"  # not silently turned into a number


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"", "empty_input"),
        (b"\xff\xfe\x00bad", "invalid_encoding"),
        ("a,b\n1,2\n".encode("utf-16"), "invalid_encoding"),
        (b"a,b\n1,\x00\n", "nul_character"),
    ],
)
def test_unusable_files_are_refused_with_a_code(tmp_path: Path, content: bytes, code: str) -> None:
    with pytest.raises(InputError) as err:
        probe_file(write(tmp_path, content))
    assert err.value.code == code


def test_wrong_suffix_missing_file_and_directory_are_refused(tmp_path: Path) -> None:
    with pytest.raises(InputError) as err:
        probe_file(write(tmp_path, "a,b\n1,2\n", "x.xlsx"))
    assert err.value.code == "unsupported_file_type"
    with pytest.raises(InputError) as err:
        probe_file(str(tmp_path / "missing.csv"))
    assert err.value.code == "unreadable_file"
    (tmp_path / "dir.csv").mkdir()
    with pytest.raises(InputError) as err:
        probe_file(str(tmp_path / "dir.csv"))
    assert err.value.code == "not_a_file"
    with pytest.raises(InputError) as err:
        probe_file("relative.csv")
    assert err.value.code == "invalid_path"


def test_duplicate_headers_are_reported_as_a_header_error(tmp_path: Path) -> None:
    proposal = probe_file(write(tmp_path, "a,a\n1,2\n"))
    assert proposal["header_error"]["code"] == "duplicate_header"


def test_large_file_is_sampled_not_fully_read(tmp_path: Path) -> None:
    rows = "\n".join(f"{i},{i * 2}.5" for i in range(60_000))
    proposal = probe_file(write(tmp_path, "a,b\n" + rows + "\n"))
    assert proposal["sample_truncated"] is True and proposal["file_size"] > 256 * 1024
    assert proposal["sample_records"] <= 500


def test_explicit_choices_override_the_proposal_and_resolve_ambiguity(tmp_path: Path) -> None:
    path = write(tmp_path, "a;b\n1,5;2.5\n3,5;4.5\n")
    assert probe_file(path)["decimal"] is None
    chosen = probe_file(path, choose_decimal=",")
    assert chosen["decimal"] == "," and chosen["needs_choice"] == []
    assert {c["name"]: c["proposed_kind"] for c in chosen["columns"]} == {
        "a": "numeric",
        "b": "text",
    }
    forced = probe_file(write(tmp_path, "a,b;c\n1,2;3\n4,5;6\n", "e.csv"), choose_delimiter=";")
    assert forced["delimiter"] == ";" and [c["name"] for c in forced["columns"]] == ["a,b", "c"]
    with pytest.raises(InputError) as err:
        probe_file(path, choose_decimal="x")
    assert err.value.code == "invalid_choice"
    comma = probe_file(write(tmp_path, "a,b\n1,2\n", "f.csv"), choose_decimal=",")
    assert "decimal" in comma["needs_choice"]  # a decimal comma needs the semicolon delimiter


def test_a_few_raw_sample_rows_are_returned_for_the_preview(tmp_path: Path) -> None:
    proposal = probe_file(
        write(tmp_path, "a,b\n" + "\n".join(f"{i},x{i}" for i in range(20)) + "\n")
    )
    assert proposal["sample_rows"][0] == ["0", "x0"]
    assert len(proposal["sample_rows"]) == 8  # a bounded preview, as text exactly as in the file
