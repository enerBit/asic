import logging
from io import BytesIO, StringIO
from pathlib import Path, PureWindowsPath

# Third party imports
import pandas as pd

from asic import ASIC_FILE_CONFIG

# Local application imports
from asic.files.file import AsicFile, FileKind, VisibilityEnum

logger = logging.getLogger(__name__)

# Un valor por concepto para el día (Ley 99, CERE, COM, OCV, CUAGC, IPC, TRM del CAP,
# regulación primaria de frecuencia, FAZNI, etc.). Especificación XM 2.1.41.
FORMAT = {
    "type": "csv",
    "sep": ";",
    "encoding": "cp1252",
    "dt_fields": {},
    "dtype": {
        "CODIGO": str,
        "DESCRIPCION": str,
        "VALOR": float,
    },
}


class TDIA_SIS(AsicFile):
    kind = FileKind.TDIA_SIS
    visibility = VisibilityEnum.PUBLIC
    name_pattern = ASIC_FILE_CONFIG[kind].name_pattern
    location_pattern = ASIC_FILE_CONFIG[kind].location_pattern
    location = ASIC_FILE_CONFIG[kind].location_template
    description = ASIC_FILE_CONFIG[kind].description

    _format = FORMAT

    @property
    def path(self) -> PureWindowsPath:
        return self._path

    @property
    def year(self) -> int:
        return self._year

    @property
    def month(self) -> int:
        return self._month

    @property
    def day(self) -> int | None:
        return self._day

    @property
    def extension(self) -> str:
        return self._extension

    @property
    def version(self) -> str | None:
        return self._version

    @property
    def agent(self) -> str | None:
        return self._agent

    def preprocess(self, target: Path | BytesIO | StringIO) -> pd.DataFrame:
        """
        tdia_sis: información total diaria del sistema. Se publica un archivo por día.
        versiones: TX1, TX2, TXR, TXF, TXn

        El archivo ya trae una fila por concepto; se agrega la fecha del archivo:
            FECHA | CODIGO | DESCRIPCION | VALOR

        - FECHA: día del archivo (MMDD del nombre y año de la carpeta).
        - VALOR: número (las unidades dependen del CODIGO: $/kWh, $, %, $/USD).
        - Se descartan las filas sin CODIGO o sin VALOR.
        """
        total = self.read(target)
        total["CODIGO"] = total["CODIGO"].str.strip()
        total["DESCRIPCION"] = total["DESCRIPCION"].str.strip()
        total = total[total["CODIGO"].notna() & (total["CODIGO"] != "") & total["VALOR"].notna()].copy()

        total["FECHA"] = pd.Timestamp(year=self.year, month=self.month, day=self.day or 1)

        ret_cols = ["FECHA", "CODIGO", "DESCRIPCION", "VALOR"]
        return total[ret_cols].sort_values("CODIGO").reset_index(drop=True)
