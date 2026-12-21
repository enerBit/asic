import pathlib

import pandas as pd
import pytest
from pytest import fixture

from asic.files.definitions.tdia_sis import TDIA_SIS
from asic.files.file import pattern_to_template

from .conftest import ALL_FILES, TESTFILES

# Codigos de la especificacion de XM (2.1.41 TDIA_SISMMDD.TXn).
CODIGOS = {
    "VRFP",
    "VTAF",
    "ALYH",
    "ALYT",
    "CMCA",
    "CMGA",
    "CUAG",
    "MIFA",
    "CMOT",
    "OCVH",
    "OCVT",
    "OCVIF",
    "CERD",
    "TCAP",
    "IPCA",
    "IPGA",
    "IPOT",
    "IPCO",
    "IPP",
}


@fixture
def tdia_sis_remote_path():
    return pathlib.PureWindowsPath(ALL_FILES["tdia_sis"]["path"])


@fixture
def tdia_sis_file(tdia_sis_remote_path):
    return TDIA_SIS.from_remote_path(tdia_sis_remote_path)


@fixture
def local_tdia_sis_file(tdia_sis_file: TDIA_SIS, datafiles: pathlib.Path) -> pathlib.Path:
    relative_path = tdia_sis_file.path.relative_to(tdia_sis_file.path.anchor)
    local_file = datafiles / relative_path
    assert local_file.is_file()
    return local_file


def test_tdia_sis_metadata(tdia_sis_file: TDIA_SIS):
    assert tdia_sis_file.year == 2026
    assert tdia_sis_file.month == 10
    assert tdia_sis_file.day == 1
    assert tdia_sis_file.version == "000"
    assert tdia_sis_file.agent is None


@TESTFILES
def test_tdia_sis_read(tdia_sis_file: TDIA_SIS, local_tdia_sis_file):
    data = tdia_sis_file.read(local_tdia_sis_file)
    assert len(data) == 19
    assert list(data.columns) == ["CODIGO", "DESCRIPCION", "VALOR"]


@TESTFILES
def test_tdia_sis_validate_raw(tdia_sis_file: TDIA_SIS, local_tdia_sis_file):
    assert tdia_sis_file.validate_raw(local_tdia_sis_file.read_bytes())


@TESTFILES
def test_tdia_sis_preprocess(tdia_sis_file: TDIA_SIS, local_tdia_sis_file):
    data = tdia_sis_file.preprocess(local_tdia_sis_file)
    assert list(data.columns) == ["FECHA", "CODIGO", "DESCRIPCION", "VALOR"]
    assert len(data) == 19
    assert set(data["CODIGO"]) == CODIGOS
    assert not data["CODIGO"].duplicated().any()
    assert (data["FECHA"] == pd.Timestamp("2026-10-01")).all()
    assert pd.api.types.is_float_dtype(data["VALOR"])


@TESTFILES
def test_tdia_sis_preprocess_values(tdia_sis_file: TDIA_SIS, local_tdia_sis_file):
    data = tdia_sis_file.preprocess(local_tdia_sis_file).set_index("CODIGO")
    assert data.loc["TCAP", "VALOR"] == pytest.approx(3912.57)
    assert data.loc["VRFP", "VALOR"] == pytest.approx(152340871.25)
    # Las descripciones con tildes se leen bien (cp1252).
    assert data.loc["ALYH", "DESCRIPCION"] == "Aportes ley 99 de 1993 para hidr\u00e1ulicos"


@pytest.mark.parametrize(
    "remote_path, year, month, day, version",
    [
        ("/RUTA/PUBLICA/DEL/FTP/2026-10/tdia_sis1001.tx1", 2026, 10, 1, "000"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-10/TDIA_SIS1031.TX2", 2026, 10, 31, "001"),
        ("/RUTA/PUBLICA/DEL/FTP/2025-01/tdia_sis0115.TxR", 2025, 1, 15, "002"),
        ("/RUTA/PUBLICA/DEL/FTP/2024-12/tdia_sis1231.TxF", 2024, 12, 31, "003"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-02/tdia_sis0228.txa", 2026, 2, 28, "-001"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/tdia_sis0301.tx3", 2026, 3, 1, "004"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/tdia_sis0301.tx12", 2026, 3, 1, "013"),
    ],
)
def test_tdia_sis_any_month_and_version(remote_path, year, month, day, version):
    """Se reconoce cualquier mes y version (TX1, TX2, TXR, TXF, TXA, TXn), con el guion bajo."""
    file = TDIA_SIS.from_remote_path(pathlib.PureWindowsPath(remote_path))
    assert (file.year, file.month, file.day, file.version) == (year, month, day, version)
    assert file.agent is None


def test_tdia_sis_does_not_match_tdia_plt():
    """TDIA_PLT es otro archivo de la misma carpeta: no debe confundirse."""
    with pytest.raises(ValueError, match="failed to extract metadata"):
        TDIA_SIS.from_remote_path(pathlib.PureWindowsPath("/RUTA/PUBLICA/DEL/FTP/2026-10/tdia_plt1001.tx1"))


def test_tdia_sis_location_template():
    template = pattern_to_template(TDIA_SIS.location_pattern)
    assert template.format(location_year=2026, location_month=10) == "/RUTA/PUBLICA/DEL/FTP/2026-10/"
