import logging
from io import BytesIO, StringIO
from pathlib import Path, PureWindowsPath

# Third party imports
import pandas as pd

from asic import ASIC_FILE_CONFIG

# Local application imports
from asic.files.file import AsicFile, FileKind, VisibilityEnum

logger = logging.getLogger(__name__)

# Las horas se leen como texto porque algunos TIPOs (banderas y casos) traen
# letras en lugar de números; VALOR se entrega como texto.
FORMAT = {
    "type": "csv",
    "sep": ";",
    "encoding": "cp1252",
    "dt_fields": {},
    "dtype": {
        "PLANTA": str,
        "TIPO": str,
        "HORA 01": str,
        "HORA 02": str,
        "HORA 03": str,
        "HORA 04": str,
        "HORA 05": str,
        "HORA 06": str,
        "HORA 07": str,
        "HORA 08": str,
        "HORA 09": str,
        "HORA 10": str,
        "HORA 11": str,
        "HORA 12": str,
        "HORA 13": str,
        "HORA 14": str,
        "HORA 15": str,
        "HORA 16": str,
        "HORA 17": str,
        "HORA 18": str,
        "HORA 19": str,
        "HORA 20": str,
        "HORA 21": str,
        "HORA 22": str,
        "HORA 23": str,
        "HORA 24": str,
    },
}


class GRIP(AsicFile):
    kind = FileKind.GRIP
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
        grip: información horaria por planta. Se publica un archivo por día.
        versiones: TX1, TX2, TXR, TXF, TXn

        Pasa el formato ancho (PLANTA, TIPO, HORA 01..HORA 24) a formato largo:
            FECHA_HORA | PLANTA | TIPO | VALOR

        - VALOR: el valor tal como viene en el archivo, como texto. La mayoría
          de TIPOs traen números (ej. "9782.47"), pero las banderas (BDRE,
          BARG, BAPR, BNAR, BNPA, INGS), los casos (CASODES, CASOMIN) y
          BANDES traen letras (ej. "I", "Caso 2"). Para operar con los
          números, convertir con pd.to_numeric filtrando por TIPO.
        - Las celdas vacías o con solo espacios se descartan.
        - HORA NN corresponde a FECHA + (NN - 1) horas.
        """
        total = self.read(target)
        fecha = pd.Timestamp(year=self.year, month=self.month, day=self.day or 1)

        long = total.melt(id_vars=["PLANTA", "TIPO"], var_name="NOMBRE HORA", value_name="VALOR")
        long["VALOR"] = long["VALOR"].str.strip()
        long = long[long["VALOR"].notna() & (long["VALOR"] != "")].copy()

        hora = long["NOMBRE HORA"].str.slice(start=-2).astype(int) - 1
        long["FECHA_HORA"] = fecha + pd.to_timedelta(hora, unit="h")

        ret_cols = ["FECHA_HORA", "PLANTA", "TIPO", "VALOR"]
        return long[ret_cols].sort_values(["PLANTA", "TIPO", "FECHA_HORA"]).reset_index(drop=True)
