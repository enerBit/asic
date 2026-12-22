import logging
from collections import defaultdict
from io import BytesIO, StringIO
from pathlib import Path, PureWindowsPath

import pandas as pd

from asic import ASIC_FILE_CONFIG
from asic.files.file import AsicFile, FileKind, VisibilityEnum

logger = logging.getLogger(__name__)

# Conceptos del estandar de informacion del ASIC (seccion 3.2.22), mas ERMICM,
# que viene en los archivos publicados pero no esta en el estandar. No se usan
# para rechazar archivos: si XM agrega o renombra uno, se lee igual y se avisa
# en el log.
KNOWN_CONCEPTS = [
    "RRIM $",
    "CERE $/KWH",
    "VR $",
    "VD $",
    "F $",
    "VR de la DDVV en $",
    "DE TIE kWh",
    "ERMICM",
]

FORMAT = {
    "type": "csv",
    "sep": ";",
    "encoding": "cp1252",
    "dt_fields": {},
    "required_columns": ["SUBMERCADO"],
    "known_columns": ["SUBMERCADO", *KNOWN_CONCEPTS],
    "dtype": defaultdict[str, type](lambda: float, {"SUBMERCADO": str}),
}


class CXCSB(AsicFile):
    kind = FileKind.CXCSB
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
        cxcsb: calculo mensual del cargo por confiabilidad por submercado de
        generacion. Se publica un archivo por mes.
        versiones: TXR, TXF, TXA, TXn (XM lo publica a partir de TXR)

        Pasa el formato ancho (una columna por concepto) a formato largo:
            FECHA | SUBMERCADO | CONCEPTO | VALOR

        - FECHA: primer dia del mes (MM del nombre y ano de la carpeta).
        - CONCEPTO: nombre de la columna original:
            RRIM $: remuneracion real individual del mes.
            CERE $/KWH: costo equivalente real de energia.
            VR $: valor a recaudar.
            VD $: valor a distribuir.
            F $: diferencia entre el valor a distribuir y el valor a recaudar.
            VR de la DDVV en $: valor a recaudar por las compras de DDVV.
            DE TIE kWh: descuento TIE (resolucion CREG 200 de 2017).
            ERMICM: sin descripcion en el estandar de informacion.
        - VALOR: numero; las unidades las indica el CONCEPTO.
        - Se descartan las filas sin SUBMERCADO o sin VALOR.
        """
        total = self.read(target)
        total.columns = total.columns.str.strip()
        total["SUBMERCADO"] = total["SUBMERCADO"].str.strip()
        total = total[total["SUBMERCADO"].notna() & (total["SUBMERCADO"] != "")]

        long = total.melt(id_vars=["SUBMERCADO"], var_name="CONCEPTO", value_name="VALOR")
        long = long[long["VALOR"].notna()].copy()
        long["FECHA"] = pd.Timestamp(year=self.year, month=self.month, day=1)

        ret_cols = ["FECHA", "SUBMERCADO", "CONCEPTO", "VALOR"]
        return long[ret_cols].sort_values(["SUBMERCADO", "CONCEPTO"]).reset_index(drop=True)
