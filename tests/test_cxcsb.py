import logging
import pathlib
from io import BytesIO

import pandas as pd
import pytest
from pytest import fixture

from asic.files.definitions.cxcsb import CXCSB, KNOWN_CONCEPTS
from asic.files.file import pattern_to_template

from .conftest import ALL_FILES, TESTFILES

SUBMERCADOS = {"XXA1", "XXA2", "XXB1", "XXB2", "XXC1"}


@fixture
def cxcsb_remote_path():
    return pathlib.PureWindowsPath(ALL_FILES["cxcsb"]["path"])


@fixture
def cxcsb_file(cxcsb_remote_path):
    return CXCSB.from_remote_path(cxcsb_remote_path)


@fixture
def local_cxcsb_file(cxcsb_file: CXCSB, datafiles: pathlib.Path) -> pathlib.Path:
    relative_path = cxcsb_file.path.relative_to(cxcsb_file.path.anchor)
    local_file = datafiles / relative_path
    assert local_file.is_file()
    return local_file


def test_cxcsb_metadata(cxcsb_file: CXCSB):
    assert cxcsb_file.year == 2026
    assert cxcsb_file.month == 10
    assert cxcsb_file.day is None
    assert cxcsb_file.version == "003"
    assert cxcsb_file.agent is None


@TESTFILES
def test_cxcsb_read(cxcsb_file: CXCSB, local_cxcsb_file):
    data = cxcsb_file.read(local_cxcsb_file)
    assert len(data) == 5
    assert list(data.columns) == ["SUBMERCADO", *KNOWN_CONCEPTS]


@TESTFILES
def test_cxcsb_validate_raw(cxcsb_file: CXCSB, local_cxcsb_file, caplog):
    with caplog.at_level(logging.WARNING, logger="asic.files.file"):
        assert cxcsb_file.validate_raw(local_cxcsb_file.read_bytes())
    assert caplog.text == ""


@TESTFILES
def test_cxcsb_preprocess(cxcsb_file: CXCSB, local_cxcsb_file):
    data = cxcsb_file.preprocess(local_cxcsb_file)
    assert list(data.columns) == ["FECHA", "SUBMERCADO", "CONCEPTO", "VALOR"]
    assert len(data) == 5 * len(KNOWN_CONCEPTS)
    assert set(data["SUBMERCADO"]) == SUBMERCADOS
    assert set(data["CONCEPTO"]) == set(KNOWN_CONCEPTS)
    assert not data.duplicated(["SUBMERCADO", "CONCEPTO"]).any()
    assert (data["FECHA"] == pd.Timestamp("2026-10-01")).all()
    assert pd.api.types.is_float_dtype(data["VALOR"])


@TESTFILES
def test_cxcsb_preprocess_values(cxcsb_file: CXCSB, local_cxcsb_file):
    data = cxcsb_file.preprocess(local_cxcsb_file).set_index(["SUBMERCADO", "CONCEPTO"])["VALOR"]
    assert data["XXA1", "VR $"] == pytest.approx(1000000.25)
    assert data["XXA2", "F $"] == pytest.approx(-250000)
    assert data["XXB1", "DE TIE kWh"] == pytest.approx(1500.25123456789)
    assert data["XXB2", "ERMICM"] == pytest.approx(4321.5)


def test_cxcsb_preprocess_drops_rows_without_submercado(cxcsb_file: CXCSB):
    raw = b"SUBMERCADO; VR $\r\n XXA1 ;1.5\r\n;2\r\n  ;3\r\n"
    data = cxcsb_file.preprocess(BytesIO(raw))
    assert data[["SUBMERCADO", "CONCEPTO", "VALOR"]].values.tolist() == [["XXA1", "VR $", 1.5]]


def test_cxcsb_preprocess_drops_empty_values(cxcsb_file: CXCSB):
    raw = b"SUBMERCADO;VR $;VD $\r\nXXA1;1.5;\r\nXXA2;0;2\r\n"
    data = cxcsb_file.preprocess(BytesIO(raw))
    assert data[["SUBMERCADO", "CONCEPTO", "VALOR"]].values.tolist() == [
        ["XXA1", "VR $", 1.5],
        ["XXA2", "VD $", 2.0],
        ["XXA2", "VR $", 0.0],
    ]


def test_cxcsb_new_concept_is_accepted_with_warning(cxcsb_file: CXCSB, caplog):
    raw = b"SUBMERCADO;VR $;CONCEPTO NUEVO $\r\nXXA1;1;2.5\r\n"
    with caplog.at_level(logging.WARNING, logger="asic.files.file"):
        assert cxcsb_file.validate_raw(raw)
    assert "CONCEPTO NUEVO $" in caplog.text
    data = cxcsb_file.preprocess(BytesIO(raw)).set_index("CONCEPTO")["VALOR"]
    assert data["CONCEPTO NUEVO $"] == 2.5


def test_cxcsb_validate_raw_missing_submercado(cxcsb_file: CXCSB):
    assert not cxcsb_file.validate_raw(b"VR $;VD $\r\n1;2\r\n")


@pytest.mark.parametrize(
    "remote_path, year, month, version",
    [
        ("/RUTA/PUBLICA/DEL/FTP/2026-10/cxcsb10.tx2", 2026, 10, "001"),
        ("/RUTA/PUBLICA/DEL/FTP/2025-01/CXCSB01.TxR", 2025, 1, "002"),
        ("/RUTA/PUBLICA/DEL/FTP/2024-12/cxcsb12.TxF", 2024, 12, "003"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-02/cxcsb02.txa", 2026, 2, "-001"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/cxcsb03.tx3", 2026, 3, "004"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/cxcsb03.tx12", 2026, 3, "013"),
    ],
)
def test_cxcsb_any_month_and_version(remote_path, year, month, version):
    """Se reconoce cualquier mes y version; el nombre solo trae el mes."""
    file = CXCSB.from_remote_path(pathlib.PureWindowsPath(remote_path))
    assert (file.year, file.month, file.day, file.version) == (year, month, None, version)


@pytest.mark.parametrize("name", ["cxcpre10.txf", "cxcsb1001.txf"])
def test_cxcsb_does_not_match_other_files(name):
    """No se confunde con CXCPRE ni con un nombre diario (MMDD)."""
    with pytest.raises(ValueError):
        CXCSB.from_remote_path(pathlib.PureWindowsPath(f"/RUTA/PUBLICA/DEL/FTP/2026-10/{name}"))


def test_cxcsb_location_template():
    template = pattern_to_template(CXCSB.location_pattern)
    assert template.format(location_year=2026, location_month=10) == "/RUTA/PUBLICA/DEL/FTP/2026-10/"
