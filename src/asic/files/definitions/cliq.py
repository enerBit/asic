import logging
from collections import defaultdict
from io import BytesIO, StringIO
from pathlib import Path, PureWindowsPath

import pandas as pd

from asic import ASIC_FILE_CONFIG
from asic.files.file import AsicFile, FileKind, VisibilityEnum

logger = logging.getLogger(__name__)

KNOWN_CONCEPTS = [
    "VENTAS BOLSA",
    "VENTAS BOLSA kwh",
    "VENTAS DESVIACION",
    "VENTAS DESVIACION kwh",
    "VENTAS BOLSA $",
    "VENTAS DESVIACION $",
    "COMPRAS BOLSA",
    "COMPRAS BOLSA kwh",
    "COMPRAS BOLSA $",
    "COMPRAS BOLSA CON SALDO NETO TIE M\u00c9RITO ($)",
]

ID_COLUMNS = ["AGENTE", "TIPO AGENTE"]

FORMAT = {
    "type": "csv",
    "sep": ";",
    "encoding": "cp1252",
    "dt_fields": {},
    "required_columns": ID_COLUMNS,
    "known_columns": [*ID_COLUMNS, *KNOWN_CONCEPTS],
    "dtype": defaultdict[str, type](lambda: float, dict.fromkeys(ID_COLUMNS, str)),
}


class CLIQ(AsicFile):
    kind = FileKind.CLIQ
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
        cliq: liquidacion diaria de los agentes comercializadores. Se publica un archivo por dia.
        versiones: TX1, TX2, TXR, TXF, TXA, TXn

        Pasa el formato ancho (una columna por concepto) a formato largo:
            FECHA | AGENTE | TIPO AGENTE | CONCEPTO | VALOR

        - FECHA: dia del archivo (MMDD del nombre y ano de la carpeta).
        - CONCEPTO: nombre de la columna original (ventas/compras en bolsa y
          desviaciones, en kWh o en $). Como en AFAC, se toman todas las
          columnas distintas de AGENTE y TIPO AGENTE: un concepto nuevo de XM
          se incluye y validate_raw lo reporta en el log.
        - VALOR: numero; las unidades las indica el CONCEPTO.
        - Se descartan las filas sin AGENTE o sin VALOR.
        """
        total = self.read(target)
        total = total.rename(columns=lambda c: str(c).strip())
        for column in ID_COLUMNS:
            total[column] = total[column].str.strip()
        total = total[total["AGENTE"].notna() & (total["AGENTE"] != "")]

        long = total.melt(id_vars=ID_COLUMNS, var_name="CONCEPTO", value_name="VALOR")
        long = long[long["VALOR"].notna()].copy()
        long["FECHA"] = pd.Timestamp(year=self.year, month=self.month, day=self.day or 1)

        ret_cols = ["FECHA", *ID_COLUMNS, "CONCEPTO", "VALOR"]
        return long[ret_cols].sort_values(["AGENTE", "CONCEPTO"]).reset_index(drop=True)
