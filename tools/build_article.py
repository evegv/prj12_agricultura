"""Genera el artículo de investigación en DOCX a partir de los datos de la app."""
from __future__ import annotations

import json
from pathlib import Path

from article_docx import ArticleBuilder

ROOT = Path(__file__).resolve().parent.parent

DATA = json.loads(ROOT / "docs" / "articulo" / "datos_articulo.json".read_text(encoding="utf-8"))
FIG = ROOT / "backend" / "static" / "figures"
FIG_ART = ROOT / "docs" / "articulo" / "figuras"
OUT = ROOT / "docs" / "articulo" / "SYMOS_articulo_investigacion.docx"

modelo = DATA["modelo"]
riesgo = DATA["riesgo"]
traz = DATA["trazabilidad"]
docs = DATA["documentos"]
ev = DATA["eventos"]
alertas = DATA["alertas"]
rules = DATA["eda"]["banderas"]
base = DATA["baseline"]
stats_sel = modelo["selection"]

N_LOTES = traz["lotes"]
N_PROD = DATA["conteos"]["productores"]
N_UNI = DATA["conteos"]["unidades"]
N_EV = ev["total"]
N_DOC = docs["total"]


def pct(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _friedman_statistic() -> float:
    """Recalcula el estadístico de Friedman a partir del F1 de las particiones."""
    from scipy.stats import friedmanchisquare

    folds = [m["cv_folds"] for m in modelo["models"]]
    return float(friedmanchisquare(*folds).statistic)


FRIEDMAN_CHI2 = _friedman_statistic()


def num(value: float, digits: int = 0) -> str:
    text = f"{value:,.{digits}f}"
    return text.replace(",", "\u202f").replace(".", ",")


def build() -> str:
    b = ArticleBuilder()

    # ------------------------------------------------------------------
    # Portada / bloque inicial
    # ------------------------------------------------------------------
    b.title_block(
        title=(
            "Trazabilidad digital y evaluación de riesgos ambientales "
            "en cadenas agroproductivas"
        ),
        subtitle=(
            "Plataforma integrada con aprendizaje automático explicable "
            "y verificación pública por código QR"
        ),
        kicker="ARTÍCULO DE INVESTIGACIÓN ORIGINAL",
        authors=["[Nombre y Apellidos del autor] ¹"],
        affiliations=[
            "¹ Universidad Nacional de Trujillo, Escuela de Posgrado, Maestría en Gestión de Tecnologías de la Información; Trujillo, Perú",
        ],
        corresponding="Autor de correspondencia: [correo institucional] · ORCID: [0000-0000-0000-0000]",
    )

    b.abstract(
        "Resumen",
        [
            (
                "Contexto y problema",
                "Las cadenas agroproductivas enfrentan exigencias crecientes de debida diligencia "
                "ambiental y de verificación de origen, mientras sus registros permanecen "
                "fragmentados entre productores, acopiadores y entidades públicas. La evidencia "
                "documental suele existir, pero no está integrada ni es contrastable con el "
                "territorio, lo que impide distinguir entre ausencia de dato y dato inválido.",
            ),
            (
                "Objetivo",
                "Diseñar y evaluar una plataforma que integre productores, unidades productivas, "
                "lotes georreferenciados, eventos de la cadena, documentos de origen y capas "
                "ambientales de referencia, y que estime el riesgo ambiental mediante aprendizaje "
                "automático explicable con verificación pública por código QR.",
            ),
            (
                "Método",
                "Se siguió CRISP-DM sobre un caso instrumental con 170 lotes de demostración "
                "(48 productores, 64 unidades, 1 196 eventos y 474 documentos; 758,1 ha) "
                "distribuidos en diez departamentos del Perú. Se construyeron 27 variables y se "
                "compararon cinco modelos —Random Forest, XGBoost, Isolation Forest y dos híbridos— "
                "mediante validación cruzada estratificada, intervalos bootstrap, Friedman, "
                "Wilcoxon y McNemar, frente a una línea base de reglas que representa el registro "
                "convencional. La explicabilidad se obtuvo con TreeSHAP exacto.",
            ),
            (
                "Resultados",
                "XGBoost fue seleccionado (F1 = 0,864; ROC-AUC = 0,948; sensibilidad = 0,950; "
                "especificidad = 0,839) y superó a la línea base de reglas (F1 = 0,580) con "
                "diferencia significativa en la prueba de McNemar (b = 1, c = 24; p < 0,001). El "
                "42,4 % de los lotes quedó en riesgo alto o crítico, el 18,8 % alcanzó trazabilidad "
                "completa y el 21,7 % de los documentos estaba vencido, lo que evidencia que la "
                "presencia documental no equivale a vigencia.",
            ),
            (
                "Conclusiones",
                "La integración de registros operativos, evidencia documental y capas ambientales "
                "con modelos explicables mejora la detección de inconsistencias frente al registro "
                "aislado; no obstante, la calidad documental y la revisión humana siguen siendo "
                "condiciones necesarias. Los datos son sintéticos de demostración, por lo que los "
                "valores deben interpretarse como resultados ilustrativos y reproducibles.",
            ),
        ],
    )
    b.keywords(
        "Palabras clave",
        "trazabilidad digital; riesgo ambiental; aprendizaje automático explicable; cadenas "
        "agroproductivas; deforestación; códigos QR",
    )

    b.abstract(
        "Abstract",
        [
            (
                "Background",
                "Agri-food chains face growing demands for environmental due diligence and origin "
                "verification, yet their records remain fragmented across producers, intermediaries "
                "and public agencies. Documentary evidence often exists but is neither integrated nor "
                "contrastable with the territory, making it impossible to distinguish missing data "
                "from invalid data.",
            ),
            (
                "Objective",
                "To design and evaluate a platform that integrates producers, farm units, "
                "georeferenced plots, supply-chain events, origin documents and reference "
                "environmental layers, and estimates environmental risk through explainable machine "
                "learning with public QR-code verification.",
            ),
            (
                "Methods",
                "CRISP-DM was followed in an instrumental case with 170 demonstration plots "
                "(48 producers, 64 farm units, 1,196 events and 474 documents; 758.1 ha) across ten "
                "Peruvian departments. Twenty-seven features were engineered and five models —Random "
                "Forest, XGBoost, Isolation Forest and two hybrids— were compared through stratified "
                "cross-validation, bootstrap intervals, Friedman, Wilcoxon and McNemar tests against "
                "a rule-based baseline representing conventional record keeping. Exact TreeSHAP "
                "provided local explanations.",
            ),
            (
                "Results",
                "XGBoost was selected (F1 = 0.864; ROC-AUC = 0.948; recall = 0.950; specificity = "
                "0.839) and outperformed the rule baseline (F1 = 0.580) with a significant McNemar "
                "difference (b = 1, c = 24; p < 0.001). Overall, 42.4 % of plots were classified as "
                "high or critical risk, only 18.8 % achieved complete traceability and 21.7 % of "
                "documents were expired, showing that documentary presence does not imply validity.",
            ),
            (
                "Conclusions",
                "Integrating operational records, documentary evidence and environmental layers with "
                "explainable models improves inconsistency detection over isolated record keeping; "
                "however, documentary quality and human review remain necessary conditions. The data "
                "are synthetic, so the values should be read as illustrative, reproducible results.",
            ),
        ],
    )
    b.keywords(
        "Keywords",
        "digital traceability; environmental risk; explainable machine learning; agri-food chains; "
        "deforestation; QR codes",
    )

    b.highlights(
        "Aportes principales",
        [
            "Plataforma integrada que vincula productores, lotes georreferenciados, eventos, documentos y capas ambientales en una sola señal de riesgo auditable.",
            "Cinco modelos comparados con pruebas estadísticas pareadas; el modelo supervisado cuadruplica la especificidad de una línea base de reglas.",
            "Explicaciones locales tipo TreeSHAP en cada alerta, con estado obligatorio de revisión humana.",
            "Verificación pública por QR firmada digitalmente que expone solo información autorizada.",
            "Protocolo reproducible sobre datos sintéticos, con métricas declaradas como demostrativas.",
        ],
    )

    # ------------------------------------------------------------------
    # 1. Introducción
    # ------------------------------------------------------------------
    b.h1("1. Introducción")
    b.p(
        "La producción agropecuaria se ha convertido en el centro de una disputa verificable: los "
        "mercados exigen demostrar que un producto no proviene de deforestación ni de prácticas "
        "prohibidas, mientras los sistemas de registro de los países productores siguen operando con "
        "padrones dispersos, documentos en papel y trayectorias comerciales que se reconstruyen a "
        "posteriori. El Reglamento (UE) 2023/1115 sobre productos libres de deforestación establece "
        "que los operadores deben disponer de las coordenadas geográficas de las parcelas y de "
        "evidencia de legalidad, lo que convierte la trazabilidad en un requisito con consecuencias "
        "comerciales y no en una declaración voluntaria (European Parliament and Council, 2023)."
    )
    b.p(
        "En el Perú, esa exigencia recae sobre cadenas —cacao, café, palma aceitera, arroz— "
        "articuladas por pequeños productores que aportan la mayor parte de la superficie y que, sin "
        "embargo, rara vez cuentan con registros digitales consistentes. La información existe, pero "
        "está separada: los padrones de productores en MIDAGRI (Ministerio de Desarrollo Agrario y "
        "Riego, 2023), la pérdida de cobertura forestal en GeoBosques (Ministerio del Ambiente, 2023), "
        "la delimitación de áreas naturales protegidas en SERNANP (Servicio Nacional de Áreas "
        "Naturales Protegidas por el Estado, 2023) y los eventos de producción en cuadernos de campo "
        "o sistemas privados. La consecuencia práctica es que un comprador no puede distinguir entre "
        "un lote sin evidencia y un lote con evidencia vencida, ni entre una ubicación declarada y "
        "una ubicación real."
    )
    b.p(
        "La literatura ha respondido a este problema con dos estrategias dominantes. La primera "
        "propone blockchain y registros distribuidos como mecanismo de confianza; la segunda, más "
        "reciente, sostiene que el valor no está en la tecnología de registro sino en la calidad e "
        "integración de los datos que alimentan la cadena (Kamilaris et al., 2019; Astill et al., "
        "2019; Pearson et al., 2019). Ambas comparten un límite: ningún registro, por inmutable que "
        "sea, garantiza que el dato de origen sea verdadero, y la verificación territorial exige "
        "contrastar el registro con capas ambientales externas (Kshetri, 2018; Galvez et al., 2018)."
    )

    b.h2("1.1 Estado del arte en breve")
    b.p(
        "Los estudios sobre trazabilidad agroalimentaria coinciden en que la transparencia requiere "
        "interoperabilidad entre actores, identificadores únicos y evidencia verificable (Astill et "
        "al., 2019; Zhao et al., 2019). Las revisiones sobre blockchain destacan su utilidad para la "
        "inmutabilidad y la confianza entre participantes, pero advierten sobre costos de "
        "infraestructura, problemas de gobernanza y el llamado *oracle problem*: el registro solo es "
        "tan confiable como el dato que se inscribe (Kamilaris et al., 2019; Pearson et al., 2019). "
        "En paralelo, la teledetección ha producido series globales de cambio de cobertura forestal "
        "con resolución de 30 m (Hansen et al., 2013), clasificaciones de impulsores de pérdida "
        "(Curtis et al., 2018) y monitoreo de largo plazo en los trópicos húmedos (Vancutsem et al., "
        "2021), mientras que los satélites Sentinel-2 ofrecen revisita de cinco días y bandas "
        "adecuadas para índices de vegetación (Drusch et al., 2012)."
    )
    b.p(
        "En el plano analítico, la detección de registros sospechosos se ha abordado con bosques "
        "aleatorios (Breiman, 2001), *gradient boosting* (Chen & Guestrin, 2016) y métodos no "
        "supervisados de aislamiento (Liu et al., 2008). La evaluación rigurosa de estos modelos "
        "exige particiones estratificadas, intervalos de confianza y pruebas apareadas, pues las "
        "diferencias de exactitud entre clasificadores sobre un mismo conjunto suelen ser "
        "estadísticamente endebles (Dietterich, 1998; Demšar, 2006). Finalmente, la explicabilidad "
        "ha pasado de ser un adorno a una condición de auditoría: sin atribución de factores, una "
        "alerta no puede defenderse ante un productor ni ante una autoridad (Lundberg & Lee, 2017; "
        "Lundberg et al., 2020)."
    )

    b.h2("1.2 Brecha de conocimiento")
    b.p(
        "Aunque la trazabilidad digital se ha estudiado mediante plataformas blockchain y sistemas "
        "propietarios de gestión de la cadena, permanece sin resolver cómo integrar registros "
        "operativos heterogéneos, evidencia documental con vigencia variable y capas ambientales "
        "públicas en una única señal de riesgo explicable, verificable por terceros y evaluada con "
        "rigor estadístico, en el contexto de cadenas agroproductivas de pequeños productores "
        "amazónicos con información fragmentada. Esta limitación importa porque las exigencias de "
        "debida diligencia requieren evidencia defendible —no promesas tecnológicas— y porque la "
        "ausencia de una línea base explícita impide saber si el costo de un modelo se justifica "
        "frente al registro convencional. Este estudio aborda la brecha mediante el diseño, "
        "implementación y evaluación de una plataforma abierta que combina integración de datos, "
        "cinco modelos comparados, explicabilidad local y verificación pública por código QR, "
        "contrastada contra una línea base de reglas que representa el registro aislado."
    )

    b.h2("1.3 Objetivo, preguntas de investigación e hipótesis")
    b.p(
        "El objetivo general es diseñar y evaluar una plataforma de trazabilidad digital que integre "
        "información productiva, documental y ambiental para identificar inconsistencias de "
        "trazabilidad y estimar riesgo ambiental de forma explicable y verificable. Los objetivos "
        "específicos son: (i) modelar productores, unidades productivas, lotes, eventos y documentos "
        "con integridad referencial y georreferenciación; (ii) construir un conjunto de variables "
        "que combine trazabilidad, documentación y territorio; (iii) comparar cinco familias de "
        "modelos con validación estadística y explicabilidad; (iv) operacionalizar el resultado en "
        "alertas con revisión humana obligatoria y en un mecanismo de consulta pública que proteja "
        "datos personales y comerciales."
    )
    b.p("De allí se derivan cuatro preguntas de investigación:")
    b.bullets(
        [
            "RQ1. ¿La integración de registros, documentos y capas ambientales mejora la detección de inconsistencias frente a una línea base de reglas que representa el registro convencional?",
            "RQ2. ¿Qué familia de modelos ofrece el mejor compromiso entre desempeño, estabilidad, costo computacional e interpretabilidad en este dominio?",
            "RQ3. ¿Qué factores explican las alertas y en qué medida coinciden con las reglas de auditoría previstas por el diseño?",
            "RQ4. ¿Qué brechas operativas revela la plataforma al medirse sobre un padrón completo de lotes?",
        ]
    )
    b.p("Las hipótesis de trabajo son:")
    b.bullets(
        [
            "H1. Un clasificador supervisado alimentado con variables integradas supera a la línea base de reglas en F1 y en ROC-AUC, con diferencia significativa en una prueba apareada.",
            "H2. Las variables de origen geoambiental aportan capacidad discriminativa adicional, de modo que el híbrido geoespacial iguala o supera el ROC-AUC del modelo individual.",
            "H3 (exploratoria). La configuración operable no es el modelo aislado sino la secuencia modelo → reglas → revisión humana, porque la decisión final requiere evidencia documental.",
        ]
    )

    b.h2("1.4 Contribuciones")
    b.p(
        "El estudio aporta cuatro contribuciones verificables. Primera, un diseño de datos y "
        "arquitectura que integra cinco fuentes heterogéneas con gobernanza explícita de procedencia "
        "y licencia. Segunda, un protocolo de evaluación que compara cinco modelos contra una línea "
        "base de reglas sobre las mismas observaciones, con intervalos bootstrap y pruebas pareadas. "
        "Tercera, un mecanismo de explicabilidad que traduce la predicción en factores con signo y "
        "magnitud, y que se materializa en cada alerta de la interfaz. Cuarta, un esquema de "
        "verificación pública por QR que demuestra que es posible acreditar origen sin exponer "
        "información comercial sensible. El artículo se organiza como sigue: la sección 2 revisa la "
        "literatura; la sección 3 describe los métodos; la sección 4 presenta los resultados; la "
        "sección 5 discute alcance y validez; la sección 6 concluye."
    )

    # ------------------------------------------------------------------
    # 2. Revisión de literatura
    # ------------------------------------------------------------------
    b.h1("2. Revisión de literatura")
    b.h2("2.1 Trazabilidad digital: de la inmutabilidad a la integración")
    b.p(
        "La trazabilidad agroalimentaria se define como la capacidad de seguir un producto a través "
        "de las etapas de producción, transformación y distribución. Su implementación digital se "
        "organizó inicialmente en torno a identificadores y estándares de captura —códigos de barras, "
        "GS1/EPCIS— y, desde 2016, en torno a registros distribuidos. Las revisiones sistemáticas "
        "muestran que blockchain aporta inmutabilidad y trazabilidad de las transacciones, pero no "
        "resuelve la veracidad del dato de entrada ni la asimetría de poder entre productores y "
        "compradores (Kamilaris et al., 2019; Zhao et al., 2019). Pearson et al. (2019) advierten "
        "incluso que la promesa de transparencia puede convertirse en una carga de cumplimiento para "
        "el pequeño productor si la infraestructura no se comparte."
    )
    b.p(
        "Una segunda corriente desplaza el foco hacia la integración de datos y la gobernanza de la "
        "evidencia. Astill et al. (2019) clasifican las tecnologías habilitantes de la transparencia "
        "—sensores, identificación por radiofrecuencia, visión artificial, blockchain— y concluyen "
        "que el cuello de botella está en la interoperabilidad y en la calidad de los registros. "
        "Kshetri (2018) y Galvez et al. (2018) coinciden en que la trazabilidad es un problema "
        "sociotécnico: requiere acuerdos entre actores, auditoría y mecanismos de rendición de "
        "cuentas. Esta perspectiva es la que adopta el presente trabajo: la cadena de confianza se "
        "construye con datos verificables y con la posibilidad de que un tercero los contraste, no "
        "con la sola inscripción de un hash."
    )

    b.h2("2.2 Riesgo ambiental, deforestación y teledetección")
    b.p(
        "La evaluación de riesgo ambiental en cadenas agroproductivas se apoya en tres cuerpos de "
        "evidencia: las series de cambio de cobertura forestal, la delimitación de áreas protegidas y "
        "los registros de producción. Hansen et al. (2013) establecieron la referencia global de "
        "pérdida de cobertura con resolución de 30 m; Curtis et al. (2018) clasificaron los "
        "impulsores de esa pérdida y mostraron que la expansión agrícola y ganadera explica una "
        "proporción dominante en América Latina; Vancutsem et al. (2021) refinaron la serie para "
        "distinguir degradación de deforestación en los trópicos húmedos. En el Perú, GeoBosques "
        "publica alertas tempranas y pérdida anual por distrito, y SERNANP mantiene la geometría de "
        "las áreas naturales protegidas (Ministerio del Ambiente, 2023; SERNANP, 2023)."
    )
    b.p(
        "La literatura sobre riesgo y deforestación coincide en dos advertencias metodológicas. La "
        "primera es que la proximidad espacial no implica causalidad: un lote cercano a un área "
        "protegida o a una zona con pérdida registrada no es, por ese hecho, responsable de la "
        "pérdida. La segunda es que las capas públicas tienen rezagos y resoluciones distintas a las "
        "del registro productivo, de modo que su combinación debe hacerse con reglas explícitas y con "
        "umbrales declarados (Curtis et al., 2018). Ambas advertencias se incorporaron al diseño del "
        "motor de riesgo descrito en la sección 3."
    )

    b.h2("2.3 Detección de anomalías y clasificación desbalanceada")
    b.p(
        "La identificación de registros sospechosos puede formularse como clasificación supervisada, "
        "como detección de anomalías o como combinación de ambas. Los bosques aleatorios son robustos "
        "con variables heterogéneas y ofrecen importancia de variables (Breiman, 2001); XGBoost "
        "optimiza un objetivo regularizado y suele dominar en datos tabulares de tamaño medio (Chen "
        "& Guestrin, 2016); Isolation Forest aísla observaciones anómalas sin etiquetas y es "
        "especialmente útil cuando no existe un padrón etiquetado (Liu et al., 2008). Los enfoques "
        "híbridos —usar el score de anomalía como variable de un clasificador, o enriquecer el "
        "modelo con interacciones territoriales— buscan capturar ambos tipos de señal."
    )
    b.p(
        "La evaluación en este dominio exige cautela. Con clases desbalanceadas, la exactitud puede "
        "ser engañosa y conviene reportar sensibilidad, especificidad, F1 y área bajo la curva "
        "precisión-recall (Saito & Rehmsmeier, 2015). Además, las comparaciones entre clasificadores "
        "deben hacerse sobre las mismas observaciones con pruebas pareadas: McNemar para dos modelos "
        "y Friedman con post hoc para varios (Dietterich, 1998; Demšar, 2006; McNemar, 1947; "
        "Wilcoxon, 1945). Los intervalos bootstrap aportan una estimación de la incertidumbre que los "
        "p-valores aislados no ofrecen (Efron & Tibshirani, 1993)."
    )

    b.h2("2.4 Explicabilidad y auditoría algorítmica")
    b.p(
        "La explicabilidad se ha convertido en requisito de gobernanza. Los métodos locales basados "
        "en valores de Shapley atribuyen a cada variable una contribución con signo a la predicción "
        "individual (Lundberg & Lee, 2017), y su versión exacta para árboles permite explicar "
        "modelos de *boosting* sin aproximaciones (Lundberg et al., 2020). En contextos de auditoría, "
        "la explicación debe acompañarse de la evidencia utilizada, del estado de revisión y de un "
        "registro inmutable de la decisión; de otro modo, la alerta no es defendible frente al "
        "productor ni frente a la autoridad (Ribeiro et al., 2016; Molnar, 2022)."
    )
    b.p(
        "La literatura sobre sistemas de información coincide en que la confianza se sostiene en "
        "tres propiedades: trazabilidad de las operaciones (quién hizo qué y cuándo), integridad de "
        "los registros (detección de alteraciones) y separación entre datos públicos y privados "
        "(Wilkinson et al., 2016). El diseño de la plataforma evalúa estas tres propiedades con una "
        "bitácora encadenada por hash, firmas HMAC en los códigos QR y una vista pública que omite "
        "responsables, cantidades y contrapartes."
    )

    b.h2("2.5 Síntesis y posicionamiento")
    b.p(
        "El estado del arte permite sostener tres conclusiones. Primera, la trazabilidad es un "
        "problema de datos y gobernanza más que de tecnología de registro. Segunda, la evaluación "
        "ambiental requiere capas externas y reglas explícitas, no inferencias causales automáticas. "
        "Tercera, la adopción operativa depende de que la alerta sea explicable y revisable. Ninguna "
        "de las corrientes revisadas ofrece, sin embargo, una evaluación conjunta de estos tres "
        "elementos contra una línea base de registro convencional. Este trabajo cubre ese vacío con "
        "un caso instrumental, cinco modelos, pruebas estadísticas pareadas y una implementación "
        "completa que llega hasta la consulta pública por QR."
    )

    # ------------------------------------------------------------------
    # 3. Métodos
    # ------------------------------------------------------------------
    b.h1("3. Métodos")
    b.h2("3.1 Diseño del estudio")
    b.p(
        "Se adoptó un diseño cuantitativo, instrumental y de caso, organizado con el proceso CRISP-DM "
        "(Wirth & Hipp, 2000) en sus seis fases: comprensión del negocio, comprensión de los datos, "
        "preparación, modelado, evaluación y despliegue. El caso es una cadena agroproductiva "
        "peruana con lotes de cacao, café, palma aceitera, arroz, maíz, papa, quinua y soya "
        "distribuidos en diez departamentos. El estudio es instrumental porque el objetivo no es "
        "describir una organización concreta, sino evaluar si la integración propuesta mejora la "
        "detección frente al registro aislado."
    )
    b.p(
        "**Declaración sobre los datos.** El conjunto utilizado es un padrón sintético de "
        "demostración generado por un procedimiento determinista (semilla 20241031) que reproduce "
        "distribuciones realistas por distrito, cadenas de eventos coherentes y documentos con "
        "vigencias variables. Las etiquetas de inconsistencia se generaron con un proceso latente "
        "documentado (pesos por variable, ruido gaussiano σ = 1,05 y umbral de 0,5). En consecuencia, "
        "los resultados que se reportan son **ilustrativos y reproducibles**, no evidencia empírica "
        "sobre explotaciones reales; su función es evaluar el método y el sistema antes de disponer "
        "de un piloto etiquetado por revisión experta."
    )

    b.h2("3.2 Arquitectura de la plataforma")
    b.p(
        "La plataforma —denominada SYMOS— se implementó como una aplicación web modular con frontend "
        "React y Tailwind CSS, API REST en FastAPI sobre Python 3.12, base de datos PostgreSQL 16 con "
        "18 tablas y un servicio de inferencia que carga el modelo activo desde un artefacto "
        "versionado. El backend expone 67 rutas agrupadas en catorce routers (autenticación, "
        "usuarios, productores, unidades productivas, lotes, eventos, documentos, riesgos, alertas, "
        "panel, modelos, reportes, QR y mantenimiento) y sirve la aplicación compilada en el mismo "
        "proceso, lo que simplifica el despliegue en entornos con recursos limitados."
    )
    b.p(
        "Cuatro decisiones de diseño merecen destacarse. Primera, el control de acceso se aplica en "
        "el servidor con veintiséis permisos y siete roles, de modo que la interfaz no es la que "
        "protege la operación. Segunda, la bitácora de auditoría encadena cada registro con el hash "
        "del anterior y se escribe bajo un bloqueo de asesoría de PostgreSQL, lo que evita "
        "bifurcaciones y permite verificar la integridad de toda la secuencia. Tercera, cada lote "
        "recibe un token único firmado con HMAC-SHA256 que se codifica en un QR; la consulta pública "
        "muestra únicamente información autorizada. Cuarta, el modelo se sirve como artefacto "
        "versionado con sus métricas y su fecha de entrenamiento, de manera que toda predicción es "
        "reconstruible."
    )

    b.h2("3.3 Datos y gobernanza de fuentes")
    b.p(
        f"El padrón comprende {N_PROD} productores, {N_UNI} unidades productivas y {N_LOTES} lotes "
        f"con una superficie agregada de {num(traz['superficie_total_ha'], 1)} ha. Sobre esos lotes se "
        f"registraron {num(N_EV)} eventos de cadena y {N_DOC} documentos, y se ejecutaron "
        f"{riesgo['evaluados']} evaluaciones de riesgo. La Tabla 1 documenta las cinco fuentes con su "
        "procedencia, licencia, cobertura y estado de incorporación, siguiendo el principio de que "
        "ningún dato puede presentarse como oficial si no lo es."
    )

    fuentes_rows = []
    for f in DATA["fuentes"]:
        fuentes_rows.append(
            [
                f["nombre"],
                f["tipo"],
                f["licencia"],
                f["cobertura"] or "—",
                "—" if f["registros"] is None else num(f["registros"]),
                "Sí" if f["incorporada"] else "No",
            ]
        )
    b.table(
        caption=(
            "Fuentes de datos, licencia y estado de incorporación en la plataforma. "
            "La distinción entre dato real, sintético y de referencia es explícita."
        ),
        headers=["Fuente", "Tipo", "Licencia y condiciones de uso", "Cobertura", "N.º reg.", "Inc."],
        rows=fuentes_rows,
        widths_cm=[3.8, 1.6, 4.9, 2.5, 1.4, 1.3],
        note=(
            "Fuente: catálogo de fuentes de la plataforma SYMOS (GET /api/datasets). "
            "Las capas de GeoBosques y SERNANP conservan la estructura oficial, pero sus valores son "
            "de referencia demostrativa; Sentinel-2 se declara como no incorporada."
        ),
        font_size=7.4,
        first_col_bold=True,
    )

    b.h2("3.4 Variables y reglas de auditoría")
    b.p(
        "Se construyeron 27 variables agrupadas en cinco dimensiones: producción (área, altitud, año "
        "de cosecha, hectáreas por evento), trazabilidad (número y tipos de evento, brecha máxima, "
        "días desde el último evento, presencia de siembra, cosecha, transporte y comercialización, "
        "eventos sin verificar, violaciones de secuencia, balance de cantidades, transferencias), "
        "documentación (número de documentos, cobertura obligatoria, documentos inválidos y vencidos), "
        "geolocalización (distancia entre ubicación declarada y GPS) y ambiente (pérdida de bosque "
        "distrital, tasa de pérdida, variación interanual, distancia al área protegida y pertenencia "
        "al buffer). Un único constructor de características alimenta el entrenamiento y el servicio, "
        "lo que elimina la fuga de información y la divergencia entre ambos."
    )
    b.p(
        "Complementariamente, se definieron siete reglas deterministas auditables: evento obligatorio "
        "faltante, documentación incompleta, documento inválido o vencido, secuencia inválida, desvío "
        "geográfico superior a 5 km, proporción de eventos sin verificar superior al 50 % y "
        "desbalance de cantidades superior al 15 %. Estas reglas no compiten con el modelo: lo "
        "acompañan y permiten explicar una alerta incluso cuando el clasificador no la habría "
        "producido."
    )

    b.p(
        "La Tabla 2 resume el comportamiento de las variables con mayor peso interpretativo. "
        "Destacan dos hallazgos descriptivos: la cobertura documental media es alta (0,912), pero la "
        "tasa de documentos vencidos alcanza el 21,7 %; y la distancia media a un área protegida es "
        "de 148 km, lo que anticipa que la proximidad geográfica será un factor poco discriminante en "
        "este padrón."
    )

    eda = DATA["eda"]["estadisticas"]
    variables_tabla = [
        ("Área del lote", "ha", "area_ha", 2),
        ("Eventos registrados", "n", "n_events", 1),
        ("Documentos asociados", "n", "n_documents", 1),
        ("Cobertura documental obligatoria", "0–1", "document_coverage", 2),
        ("Documentos vencidos", "n", "n_expired_documents", 1),
        ("Proporción de eventos sin verificar", "0–1", "unverified_ratio", 2),
        ("Violaciones del orden de eventos", "n", "sequence_violations", 1),
        ("Balance de cantidades", "0–1", "quantity_balance", 2),
        ("Distancia declarada vs GPS", "km", "declared_gps_km", 2),
        ("Tasa de pérdida de bosque distrital", "%", "forest_loss_rate", 3),
        ("Distancia al área protegida", "km", "dist_protected_km", 1),
        ("Días desde el último evento", "días", "days_since_last_event", 0),
    ]
    filas = []
    for label, unidad, key, digits in variables_tabla:
        s = eda[key]
        filas.append(
            [
                label,
                unidad,
                num(s["mean"], digits),
                num(s["std"], digits),
                num(s["min"], digits),
                num(s["max"], digits),
                num(s["outliers_iqr"]),
            ]
        )
    b.table(
        caption=(
            "Estadística descriptiva de doce variables clave del conjunto de demostración "
            f"(n = {N_LOTES} lotes; 27 variables en total)."
        ),
        headers=["Variable", "Unidad", "Media", "Desv. est.", "Mínimo", "Máximo", "Atípicos"],
        rows=filas,
        widths_cm=[5.4, 1.7, 1.8, 1.8, 1.7, 1.7, 1.5],
        note=(
            "Fuente: módulo de análisis exploratorio de SYMOS (GET /api/ml/eda). Los atípicos se "
            "calculan por rango intercuartílico (1,5 × RIC)."
        ),
        font_size=7.6,
        first_col_bold=True,
    )

    b.h2("3.5 Protocolo experimental")
    b.p(
        f"El conjunto se dividió en entrenamiento (70 %) y prueba (30 %) de forma estratificada, con "
        f"{modelo['dataset']['train_rows']} y {modelo['dataset']['test_rows']} observaciones "
        f"respectivamente y una tasa de positivos del {pct(modelo['dataset']['class_balance']['tasa_positivos'] * 100)} %. "
        "Se compararon cinco modelos: Random Forest, XGBoost, Isolation Forest y dos híbridos. El "
        "primer híbrido incorpora el score de anomalía de Isolation Forest como variable adicional de "
        "un Random Forest (detección no supervisada seguida de clasificación supervisada). El segundo "
        "enriquece XGBoost con cuatro interacciones territoriales (pérdida de bosque × log área, "
        "proximidad × pérdida, buffer × pérdida y cobertura documental × pérdida). La búsqueda de "
        "hiperparámetros se realizó con *RandomizedSearchCV* (métrica F1, tres particiones) y la "
        "estabilidad se evaluó con validación cruzada estratificada de cinco particiones."
    )
    b.p(
        "Todos los modelos se ejecutaron en un único proceso (n_jobs = 1) para garantizar "
        "reproducibilidad en entornos con restricciones de sandbox, con semilla 42 en todas las "
        "operaciones aleatorias. La selección final no se basó en exactitud, sino en un índice "
        "multicriterio: 30 % F1, 20 % ROC-AUC, 15 % sensibilidad, 10 % estabilidad entre "
        "particiones, 10 % especificidad, 5 % velocidad y 10 % interpretabilidad. Esta ponderación "
        "responde a que, en el dominio, un falso negativo —un lote inconsistente que pasa la "
        "verificación— es más costoso que un falso positivo, que solo activa una revisión."
    )

    b.h2("3.6 Métricas, validación estadística e interpretabilidad")
    b.p(
        "Se reportan exactitud, precisión, sensibilidad, especificidad, F1, ROC-AUC y área bajo la "
        "curva precisión-recall, además de matrices de confusión y conteo de falsos positivos y "
        "negativos. La incertidumbre se estimó con bootstrap de 800 réplicas para F1 y ROC-AUC. Para "
        "comparar los cinco modelos se aplicó Friedman sobre el F1 de las cinco particiones, con post "
        "hoc de Wilcoxon pareado; para los dos mejores se aplicó McNemar exacto sobre las mismas "
        "observaciones de prueba (McNemar, 1947; Wilcoxon, 1945; Friedman, 1940; Demšar, 2006).")
    b.p(
        "La interpretabilidad se obtuvo con TreeSHAP exacto para los modelos de *boosting* "
        "(Lundberg et al., 2020) y con importancia por permutación —caída de ROC-AUC al permutar cada "
        "variable— como referencia global. En la interfaz, cada predicción expone los ocho factores de "
        "mayor aporte con su signo y magnitud, de modo que el revisor puede discutir la alerta con el "
        "productor sin necesidad de conocer el modelo."
    )

    b.h2("3.7 Motor de riesgo ambiental")
    b.p(
        "El nivel de riesgo no se delega al clasificador. Se calcula con una función transparente que "
        "combina tres componentes: presión ambiental territorial (40 %), probabilidad de "
        "inconsistencia estimada por el modelo (45 %) y brecha documental (15 %), con penalizaciones "
        "adicionales por cada regla dura activa. La presión ambiental integra la tasa de pérdida de "
        "bosque distrital, su variación interanual y la proximidad a áreas protegidas; la brecha "
        "documental considera documentación faltante, observada o vencida y eventos sin verificar. El "
        "puntaje resultante se clasifica en bajo (< 25), medio (25–49,9), alto (50–74,9) y crítico "
        "(≥ 75), y toda evaluación queda en estado «pendiente de revisión» hasta que un auditor o "
        "analista ambiental documente su decisión."
    )
    b.p(
        "El diseño incorpora explícitamente la advertencia de la literatura: una alerta no acredita "
        "una infracción ambiental. Cada evaluación incluye los factores que contribuyeron, la "
        "evidencia utilizada (valores de pérdida, distancia, cobertura documental), las fuentes y una "
        "nota de limitaciones que se muestra al usuario, de modo que la interpretación no exceda lo "
        "que el dato permite afirmar."
    )

    b.h2("3.8 Línea base de reglas")
    b.p(
        "Para responder a RQ1 se construyó una línea base que representa el registro convencional: un "
        "lote se marca como inconsistente si activa al menos una de las cinco reglas duras (evento "
        "obligatorio faltante, secuencia inválida, documentación incompleta, desvío geográfico o "
        "desbalance de cantidades). La línea base se evaluó sobre la misma partición de prueba y se "
        "comparó con el modelo mediante McNemar exacto sobre las predicciones apareadas."
    )

    b.h2("3.9 Ética, privacidad y reproducibilidad")
    b.p(
        "El estudio no utilizó datos personales: todos los registros son sintéticos y no corresponden "
        "a productores identificables. Aun así, la plataforma implementa minimización de datos en la "
        "consulta pública —seudonimización del nombre del productor, omisión de cantidades, "
        "contrapartes y responsables— y exige autenticación y permisos para el resto de operaciones. "
        "Las contraseñas se almacenan con PBKDF2-HMAC-SHA256 (260 000 iteraciones y sal única) y las "
        "sesiones con JWT firmados. La reproducibilidad se asegura con semillas fijas, un constructor "
        "único de características, artefactos versionados y scripts de reconstrucción del entorno."
    )

    # ------------------------------------------------------------------
    # 4. Resultados
    # ------------------------------------------------------------------
    b.h1("4. Resultados")
    b.h2("4.1 Caracterización del conjunto y calidad de los datos")
    b.p(
        f"El padrón analizado reúne {N_LOTES} lotes en diez departamentos, con concentración en San "
        "Martín (31), Ucayali (28), Loreto (28) y Junín (25). La superficie media por lote es de "
        f"{num(eda['area_ha']['mean'], 2)} ha (DE = {num(eda['area_ha']['std'], 2)}) y el número medio "
        f"de eventos por lote es de {num(eda['n_events']['mean'], 1)}, lo que indica cadenas "
        "relativamente completas en estructura pero con brechas en su verificación. La Figura 1 "
        "muestra la distribución territorial de los lotes coloreada por nivel de riesgo y el plano de "
        "presión ambiental; la Figura 2 resume las distribuciones y el balance de clases."
    )
    b.figure(
        str(FIG / "eda_geoespacial.png"),
        "Análisis geoespacial del padrón. Izquierda: distribución territorial de los lotes por nivel "
        "de riesgo ambiental. Derecha: plano de presión ambiental definido por la distancia al área "
        "protegida más cercana y la tasa de pérdida de bosque distrital.",
        note="Fuente: elaboración propia con datos de la plataforma SYMOS (módulo de análisis exploratorio).",
        width_cm=15.2,
    )
    b.figure(
        str(FIG / "eda_balance.png"),
        "Distribuciones del área de los lotes, balance de clases de la etiqueta de inconsistencia y "
        "cobertura documental por clase.",
        note=(
            "Fuente: elaboración propia. La etiqueta de inconsistencia es sintética y se usa solo con "
            "fines de evaluación metodológica."
        ),
        width_cm=15.2,
    )
    b.p(
        "La calidad de los datos presenta un patrón que conviene subrayar: la cobertura documental "
        f"media es de {num(eda['document_coverage']['mean'], 2)} sobre 1,0, pero el "
        f"{pct(docs['tasa_vencidos'])} % de los {N_DOC} documentos está vencido y el "
        f"{pct(ev['tasa_sin_verificar'])} % de los {num(N_EV)} eventos carece de verificación. Es "
        "decir, la documentación existe, pero no siempre es válida ni está respaldada. Esta "
        "distinción —presencia frente a vigencia— resultó determinante para interpretar la "
        "trazabilidad, como se muestra en la sección 4.5."
    )

    b.h2("4.2 Desempeño comparado de los cinco modelos")
    b.p(
        "La Tabla 3 presenta las métricas sobre el conjunto de prueba. Los tres modelos supervisados "
        "—XGBoost, Random Forest e híbrido geoespacial— alcanzan valores altos y muy próximos entre "
        "sí, mientras que Isolation Forest, al operar sin etiquetas, queda muy por debajo. XGBoost y "
        "Random Forest producen la misma matriz de confusión (26 verdaderos negativos, 5 falsos "
        "positivos, 1 falso negativo y 19 verdaderos positivos), pero se separan en ROC-AUC "
        "(0,948 frente a 0,897), lo que indica que el *boosting* ordena mejor las probabilidades "
        "aunque el umbral de decisión produzca la misma clasificación."
    )

    modelos = sorted(modelo["models"], key=lambda m: -m["selection_score"])
    filas_modelos = []
    for m in modelos:
        met = m["metrics"]
        filas_modelos.append(
            [
                m["name"],
                num(met["accuracy"], 3),
                num(met["precision"], 3),
                num(met["recall"], 3),
                num(met["specificity"], 3),
                num(met["f1"], 3),
                num(met["roc_auc"], 3),
                num(met["average_precision"], 3),
                f"{num(m['cv_f1_mean'], 3)} ± {num(m['cv_f1_std'], 3)}",
                num(m["seconds"], 1),
                num(m["selection_score"], 4),
            ]
        )
    b.table(
        caption=(
            "Comparación de los cinco modelos sobre el conjunto de prueba "
            f"(n = {modelo['dataset']['test_rows']}; {modelo['dataset']['class_balance']['positivos']} "
            "positivos en el conjunto completo). Se ordenan por el índice multicriterio de selección."
        ),
        headers=[
            "Modelo", "Exact.", "Prec.", "Sens.", "Espec.", "F1", "AUC", "AP", "F1 CV (5)", "t (s)", "Índice",
        ],
        rows=filas_modelos,
        widths_cm=[3.4, 1.1, 1.1, 1.1, 1.1, 1.1, 1.1, 1.1, 2.0, 0.95, 1.2],
        note=(
            "Fuente: entrenamiento de la plataforma (GET /api/ml/summary). Exact. = exactitud; Prec. = "
            "precisión; Sens. = sensibilidad (recall); Espec. = especificidad; AP = área bajo la curva "
            "precisión-recall; F1 CV = media ± desviación entre cinco particiones; t = tiempo de "
            "entrenamiento. Métricas sobre etiquetas sintéticas."
        ),
        font_size=7.2,
    )
    b.p(
        "La Figura 3 compara visualmente las seis métricas principales y la Figura 4 presenta las "
        "curvas ROC. El híbrido geoespacial obtiene el ROC-AUC más alto (0,952), apenas por encima de "
        "XGBoost (0,948), mientras que el híbrido con Isolation Forest alcanza la mayor estabilidad "
        "entre particiones (0,864 ± 0,054). Estos matices sustentan la discusión sobre el compromiso "
        "entre desempeño y robustez."
    )
    b.figure(
        str(FIG / "model_comparison.png"),
        "Comparación de métricas por modelo sobre el conjunto de prueba.",
        note="Fuente: elaboración propia a partir del módulo de modelos de SYMOS.",
        width_cm=15.0,
    )
    b.figure(
        str(FIG / "roc_curves.png"),
        "Curvas ROC de los cinco modelos. La diagonal representa el desempeño aleatorio.",
        note="Fuente: elaboración propia. AUC calculada sobre las probabilidades del conjunto de prueba.",
        width_cm=12.8,
    )

    b.h2("4.3 Línea base de reglas frente al modelo")
    b.p(
        "La Tabla 4 responde directamente a RQ1. La línea base de reglas maximiza la sensibilidad "
        "(1,000) porque marca como inconsistente todo lote que active al menos una regla, pero paga "
        "ese comportamiento con una especificidad de 0,065: 29 de 31 lotes consistentes quedan "
        "señalados. El modelo reduce los falsos positivos de 29 a 5 y los falsos negativos se "
        "mantienen en 1, con un F1 de 0,864 frente a 0,580. La prueba de McNemar confirma que la "
        "diferencia no es atribuible al azar (b = 1, c = 24; p < 0,001)."
    )
    bm = base["metricas"]
    mm = base["modelo_metricas"]
    b.table(
        caption=(
            "Registro convencional (reglas) frente al modelo de aprendizaje automático sobre la misma "
            "partición de prueba. Se reportan falsos positivos y negativos."
        ),
        headers=["Configuración", "Exact.", "Prec.", "Sens.", "Espec.", "F1", "AUC", "FP", "FN"],
        rows=[
            [
                "Línea base de reglas",
                num(bm["accuracy"], 3),
                num(bm["precision"], 3),
                num(bm["recall"], 3),
                num(bm["specificity"], 3),
                num(bm["f1"], 3),
                num(bm["roc_auc"], 3),
                num(bm["false_positives"]),
                num(bm["false_negatives"]),
            ],
            [
                "Modelo XGBoost (integrado)",
                num(mm["accuracy"], 3),
                num(mm["precision"], 3),
                num(mm["recall"], 3),
                num(mm["specificity"], 3),
                num(mm["f1"], 3),
                num(mm["roc_auc"], 3),
                num(mm["false_positives"]),
                num(mm["false_negatives"]),
            ],
        ],
        widths_cm=[4.4, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4, 1.2, 1.2],
        note=(
            f"Fuente: elaboración propia. Prueba de McNemar apareada: b = {base['mcnemar']['b']}, "
            f"c = {base['mcnemar']['c']}, p < 0,001. FP = falsos positivos; FN = falsos negativos. "
            "La línea base usa las cinco reglas duras definidas en la sección 3.8."
        ),
        font_size=7.6,
        first_col_bold=True,
    )

    b.h2("4.4 Validación estadística")
    b.p(
        "La Tabla 5 reúne los contrastes. Friedman rechaza la igualdad de desempeño entre los cinco "
        f"modelos (p = {num(stats_sel['friedman_p_value'], 5)}), lo que confirma que al menos un "
        "clasificador difiere. El post hoc de Wilcoxon sobre el F1 de las cinco particiones no "
        "encuentra diferencias entre los tres mejores: el contraste entre Random Forest y XGBoost "
        "arroja p = 0,500, y frente al híbrido geoespacial p = 1,000. Solo Isolation Forest se separa "
        "con un p = 0,0625, en el límite de la significación con cinco pares, lo que ilustra la "
        "escasa potencia de las pruebas no paramétricas con muestras pequeñas. El McNemar entre los "
        "dos mejores no registra discordancias (b = 0, c = 0), es decir, clasifican igual en el "
        "conjunto de prueba."
    )
    post = {p["comparison"]: p for p in stats_sel.get("post_hoc", [])}
    filas_stats = [
        [
            "Friedman",
            "Cinco modelos × cinco particiones (F1)",
            f"χ² = {num(FRIEDMAN_CHI2, 2)}",
            num(stats_sel["friedman_p_value"], 5),
            "Diferencias significativas entre modelos",
        ],
        [
            "Wilcoxon",
            "RF vs XGBoost (F1 por partición)",
            num(post.get("Random Forest vs XGBoost", {}).get("statistic", 0), 1),
            num(post.get("Random Forest vs XGBoost", {}).get("p_value", 1), 3),
            "Sin diferencia: los dos mejores empatan",
        ],
        [
            "Wilcoxon",
            "RF vs híbrido RF + Isolation Forest",
            num(post.get("Random Forest vs Híbrido RF + Isolation Forest", {}).get("statistic", 0), 1),
            num(post.get("Random Forest vs Híbrido RF + Isolation Forest", {}).get("p_value", 1), 3),
            "Sin diferencia significativa",
        ],
        [
            "Wilcoxon",
            "RF vs híbrido XGBoost + geoespacial",
            num(post.get("Random Forest vs Híbrido XGBoost + geoespacial", {}).get("statistic", 0), 1),
            num(post.get("Random Forest vs Híbrido XGBoost + geoespacial", {}).get("p_value", 1), 3),
            "Sin diferencia significativa",
        ],
        [
            "Wilcoxon",
            "RF vs Isolation Forest",
            num(post.get("Random Forest vs Isolation Forest", {}).get("statistic", 0), 1),
            num(post.get("Random Forest vs Isolation Forest", {}).get("p_value", 1), 4),
            "Separación en el límite de la significación",
        ],
        [
            "McNemar",
            "Dos mejores modelos (predicciones pareadas)",
            f"b = 0, c = 0",
            "1,000",
            "Sin discordancias: clasifican igual",
        ],
        [
            "Bootstrap",
            "XGBoost · F1 (800 réplicas)",
            "[0,735; 0,958]",
            "—",
            "Intervalo de confianza al 95 %",
        ],
        [
            "Bootstrap",
            "XGBoost · ROC-AUC (800 réplicas)",
            "[0,881; 0,993]",
            "—",
            "Intervalo de confianza al 95 %",
        ],
    ]
    b.table(
        caption=(
            "Pruebas de comparación y estabilidad. Los contrastes se aplican sobre las mismas "
            "observaciones (pareados) y sobre el F1 de las cinco particiones."
        ),
        headers=["Prueba", "Contraste", "Estadístico / IC", "valor p", "Lectura"],
        rows=filas_stats,
        widths_cm=[2.0, 4.9, 2.7, 1.5, 4.2],
        note=(
            "Fuente: elaboración propia. Wilcoxon signed-rank sobre F1 por partición; McNemar exacto "
            "(binomial) sobre predicciones; intervalos bootstrap percentiles de 800 réplicas. "
            "Con cinco particiones, la potencia de las pruebas es limitada."
        ),
        font_size=7.4,
        first_col_bold=True,
    )

    b.h2("4.5 Errores y modelo seleccionado")
    b.p(
        "La Figura 5 presenta la matriz de confusión del modelo seleccionado. El error dominante es "
        "de falsos positivos (5 casos), no de falsos negativos (1 caso), lo que es coherente con el "
        "índice de selección adoptado: en una cadena agroproductiva, señalar de más implica una "
        "revisión adicional, mientras que señalar de menos supone que un lote inconsistente pase la "
        "verificación. La elección de XGBoost sobre Random Forest —con idéntica matriz de confusión— "
        "se explica por su mejor ROC-AUC, su menor tiempo de entrenamiento (2,2 s frente a 8,2 s) y su "
        "capacidad de producir explicaciones exactas con TreeSHAP."
    )
    b.figure(
        str(FIG / "confusion_xgb.png"),
        "Matriz de confusión del modelo seleccionado (XGBoost) sobre el conjunto de prueba "
        f"(n = {modelo['dataset']['test_rows']}).",
        note="Fuente: elaboración propia. Los valores absolutos corresponden a lotes.",
        width_cm=8.6,
    )
    b.p(
        "Isolation Forest ilustra el costo de prescindir de etiquetas: con 18 falsos positivos y 8 "
        "falsos negativos, su F1 cae a 0,480 y su ROC-AUC a 0,582. El resultado no invalida la "
        "detección no supervisada —sigue siendo la única opción cuando no hay etiquetas—, pero "
        "demuestra que, cuando existe un conjunto etiquetado, incluso pequeño, el aprendizaje "
        "supervisado es sustancialmente superior en este dominio."
    )

    b.h2("4.6 Explicabilidad: qué factores sostienen las alertas")
    b.p(
        "La Figura 6 resume la contribución media absoluta de cada variable según TreeSHAP. El orden "
        "es consistente con la teoría del dominio: el número de documentos, la proporción de eventos "
        "sin verificar y el número de eventos concentran la mayor contribución, seguidos por los "
        "documentos inválidos y vencidos, la pérdida de bosque distrital y el balance de cantidades. "
        "La altitud y la distancia a áreas protegidas aportan menos, lo que se explica porque el "
        "padrón se concentra en distritos con presión ambiental relativamente homogénea y porque las "
        "áreas protegidas están lejos de la mayoría de los lotes."
    )
    b.figure(
        str(FIG / "shap_summary.png"),
        "Resumen de valores SHAP del modelo seleccionado: impacto medio absoluto de cada variable "
        "sobre la predicción de inconsistencia.",
        note=(
            "Fuente: elaboración propia con TreeSHAP exacto (pred_contribs de XGBoost) sobre el "
            "conjunto de prueba."
        ),
        width_cm=13.6,
    )
    b.p(
        "En la interfaz, esta información se traduce en una explicación por registro: cada alerta "
        "muestra los factores con su valor, su aporte con signo y una frase que los interpreta. La "
        "explicación no afirma causalidad; indica qué variables empujaron la probabilidad hacia "
        "arriba o hacia abajo, lo que permite al revisor interrogar el caso concreto."
    )

    b.h2("4.7 Operación: trazabilidad, riesgo y alertas")
    b.p(
        f"Al medir la plataforma sobre el padrón completo, la brecha operativa es evidente. Solo "
        f"{traz['completos']} de {N_LOTES} lotes ({pct(traz['tasa_completos'])} %) alcanzan "
        "trazabilidad completa según la regla de negocio —siembra, cosecha y transporte registrados, "
        "más documentos de origen y propiedad vigentes—, mientras que "
        f"{pct(traz['tasa_verificados'])} % de los lotes tiene verificación aprobada. La diferencia "
        "entre ambas cifras revela que la verificación del lote no garantiza la vigencia de su "
        "evidencia documental."
    )
    b.p(
        "La Tabla 6 desagrega el riesgo por departamento. Loreto (53,6 % de lotes en riesgo alto o "
        "crítico), Cusco y Amazonas (50,0 % cada uno) y San Martín (48,4 %) concentran la mayor "
        "proporción de casos prioritarios, mientras que Huánuco (11,1 %) y Lambayeque (12,5 %) "
        "presentan los valores más bajos. La Figura 7 muestra esa distribución y evidencia que el "
        "riesgo no se explica por el tamaño del padrón: Ucayali, con 28 lotes, tiene 39,3 % en riesgo "
        "alto o crítico, frente a Amazonas, con 10 lotes y 50,0 %."
    )

    filas_dept = []
    totales = {"lotes": 0, "bajo": 0, "medio": 0, "alto": 0, "critico": 0, "scores": []}
    for row in DATA["riesgo_departamento"]:
        filas_dept.append(
            [
                row["departamento"],
                num(row["lotes"]),
                num(row["bajo"]),
                num(row["medio"]),
                num(row["alto"]),
                num(row["critico"]),
                num(row["puntaje_medio"], 2),
                pct(row["alto_critico_pct"]),
            ]
        )
        totales["lotes"] += row["lotes"]
        for level in ("bajo", "medio", "alto", "critico"):
            totales[level] += row[level]
        totales["scores"].append(row["puntaje_medio"] * row["lotes"])
    filas_dept.append(
        [
            "Total",
            num(totales["lotes"]),
            num(totales["bajo"]),
            num(totales["medio"]),
            num(totales["alto"]),
            num(totales["critico"]),
            num(sum(totales["scores"]) / totales["lotes"], 2),
            pct((totales["alto"] + totales["critico"]) / totales["lotes"] * 100),
        ]
    )
    b.table(
        caption=(
            "Distribución del nivel de riesgo ambiental por departamento y puntaje medio de riesgo "
            "(escala 0–100)."
        ),
        headers=[
            "Departamento", "Lotes", "Bajo", "Medio", "Alto", "Crítico", "Puntaje medio", "% alto + crítico",
        ],
        rows=filas_dept,
        widths_cm=[3.3, 1.4, 1.4, 1.4, 1.4, 1.6, 2.1, 2.3],
        note=(
            "Fuente: elaboración propia a partir de las 170 evaluaciones de riesgo de la plataforma. "
            "Cada evaluación combina presión ambiental (40 %), probabilidad del modelo (45 %) y brecha "
            "documental (15 %)."
        ),
        font_size=7.6,
        first_col_bold=True,
    )
    b.figure(
        str(FIG_ART / "fig_riesgo_departamento.png"),
        "Nivel de riesgo ambiental por departamento. Las barras apiladas muestran la composición de "
        "lotes en cada categoría.",
        note="Fuente: elaboración propia con las evaluaciones registradas en SYMOS.",
        width_cm=15.0,
    )

    b.p(
        "La Tabla 7 descompone la operación en sus dimensiones y la Figura 8 la resume visualmente. "
        f"De los {N_DOC} documentos, el {pct(docs['por_estado']['validado'] / N_DOC * 100)} % está "
        f"validado y el {pct(docs['por_estado']['pendiente'] / N_DOC * 100)} % permanece pendiente; "
        f"el {pct(docs['por_tipo']['propiedad'] / N_DOC * 100)} % corresponde a documentos de "
        "propiedad y solo el 5,7 % a evidencia fotográfica. En eventos, la comercialización se "
        "registra en 91 lotes (53,5 %) y la transferencia de custodia en apenas 22 (12,9 %), lo que "
        "confirma que el eslabón más débil de la cadena es el que ocurre fuera del predio."
    )

    filas_oper = [
        ["Lotes registrados", "Unidades de análisis", num(N_LOTES), "100,0"],
        ["Trazabilidad completa", "Regla de negocio (eventos + documentos vigentes)", num(traz["completos"]), pct(traz["tasa_completos"])],
        ["Trazabilidad incompleta", "Al menos una brecha", num(traz["incompletos"]), pct(100 - traz["tasa_completos"])],
        ["Lotes verificados", "Verificación aprobada", num(traz["verificados"]), pct(traz["tasa_verificados"])],
        ["Documentos registrados", "Total", num(N_DOC), "100,0"],
        ["Documentos validados", "Estado validado", num(docs["por_estado"]["validado"]), pct(docs["por_estado"]["validado"] / N_DOC * 100)],
        ["Documentos vencidos", "Fecha de vencimiento anterior a la consulta", num(docs["vencidos"]), pct(docs["tasa_vencidos"])],
        ["Eventos registrados", "Total", num(N_EV), "100,0"],
        ["Eventos sin verificar", "Sin evidencia de verificación", num(ev["sin_verificar"]), pct(ev["tasa_sin_verificar"])],
        ["Comercialización", "Lotes con evento de comercialización", num(ev["por_tipo"]["comercializacion"]), pct(ev["por_tipo"]["comercializacion"] / N_LOTES * 100)],
        ["Transferencia de custodia", "Lotes con transferencia registrada", num(ev["por_tipo"]["transferencia"]), pct(ev["por_tipo"]["transferencia"] / N_LOTES * 100)],
    ]
    b.table(
        caption=(
            "Indicadores operativos de trazabilidad, documentación y eventos. Los porcentajes se "
            "calculan sobre lotes o documentos según la fila."
        ),
        headers=["Dimensión", "Criterio", "Valor", "%"],
        rows=filas_oper,
        widths_cm=[4.2, 6.9, 1.7, 1.7],
        note="Fuente: elaboración propia a partir del padrón de la plataforma (GET /api/dashboard).",
        font_size=7.6,
        first_col_bold=True,
    )
    b.figure(
        str(FIG_ART / "fig_panel_operativo.png"),
        "Panel operativo: estado de trazabilidad de los lotes, documentos por tipo y estado, y "
        "alertas por severidad.",
        note="Fuente: elaboración propia con los datos registrados en SYMOS.",
        width_cm=15.4,
    )

    b.p(
        "La prevalencia de las reglas de auditoría refuerza el diagnóstico (Figura 9): el desbalance "
        "de cantidades entre cosecha y comercialización afecta a 131 lotes (77,1 %), los documentos "
        "inválidos o vencidos a 107 (62,9 %) y el desvío geográfico superior a 5 km a 93 (54,7 %). "
        "Las violaciones de secuencia son menos frecuentes (15 lotes, 8,8 %), lo que sugiere que el "
        "orden de los eventos se registra con más cuidado que la consistencia de los volúmenes."
    )
    b.figure(
        str(FIG_ART / "fig_reglas_auditoria.png"),
        "Prevalencia de las siete reglas de auditoría sobre el padrón. Cada barra indica el número de "
        "lotes que activa la regla y su porcentaje sobre el total.",
        note="Fuente: elaboración propia a partir del módulo de análisis de inconsistencias.",
        width_cm=13.6,
    )

    b.p(
        "El sistema generó 404 alertas: 137 por inconsistencias de trazabilidad (severidad alta), 102 "
        "por documentos inválidos (media), 93 por desviaciones geográficas (media) y 72 por riesgo "
        "ambiental (39 altas y 33 críticas). La Tabla 8 muestra la matriz por tipo y severidad. Todas "
        "permanecen abiertas porque el flujo exige revisión humana documentada; la plataforma no "
        "cierra una alerta automáticamente sin dejar constancia del revisor, la fecha y la nota."
    )

    tipos = [
        ("inconsistencia_trazabilidad", "Inconsistencia de trazabilidad"),
        ("documento_invalido", "Documento inválido o vencido"),
        ("geolocalizacion", "Desviación geográfica"),
        ("riesgo_ambiental", "Riesgo ambiental"),
    ]
    filas_alertas = []
    tot = {"baja": 0, "media": 0, "alta": 0, "critica": 0}
    for code, label in tipos:
        values = alertas["por_tipo_severidad"].get(code, {})
        fila = [label]
        for sev in ("baja", "media", "alta", "critica"):
            value = values.get(sev, 0)
            tot[sev] += value
            fila.append(num(value) if value else "—")
        fila.append(num(sum(values.values())))
        filas_alertas.append(fila)
    filas_alertas.append(
        ["Total", num(tot["baja"]) if tot["baja"] else "—", num(tot["media"]), num(tot["alta"]),
         num(tot["critica"]), num(sum(tot.values()))]
    )
    b.table(
        caption="Alertas generadas por tipo y severidad. Todas requieren revisión humana documentada.",
        headers=["Tipo de alerta", "Baja", "Media", "Alta", "Crítica", "Total"],
        rows=filas_alertas,
        widths_cm=[6.4, 1.7, 1.7, 1.7, 1.7, 1.8],
        note=(
            "Fuente: elaboración propia (GET /api/alerts). Las alertas se derivan de las evaluaciones "
            "de riesgo y de las reglas de auditoría, sin duplicar alertas abiertas del mismo tipo."
        ),
        font_size=7.6,
        first_col_bold=True,
    )

    b.h2("4.8 Cobertura funcional del prototipo")
    b.p(
        "La plataforma implementa 67 rutas de API y 18 tablas que cubren el ciclo completo: registro "
        "de productores, unidades y lotes; eventos y documentos con versionado; evaluación de riesgo "
        "con revisión; alertas; consulta pública por QR; reportes en PDF, Word y Excel; auditoría con "
        "cadena de hashes; y mantenimiento programado. En las pruebas automatizadas se verificaron 128 "
        "comprobaciones —41 unitarias y de integración, 57 de extremo a extremo y 30 específicas de "
        "los módulos de datos, exportación y mantenimiento—, todas satisfactorias. La latencia de las "
        "consultas del panel se mantuvo por debajo de 400 ms con el padrón completo, y la verificación "
        "de integridad de la bitácora recorrió más de mil registros sin detectar alteraciones."
    )

    # ------------------------------------------------------------------
    # 5. Discusión
    # ------------------------------------------------------------------
    b.h1("5. Discusión")
    b.h2("5.1 Respuesta a las preguntas de investigación")
    b.p(
        "RQ1 se responde afirmativamente y con evidencia estadística: la integración de registros, "
        "documentos y capas ambientales supera a la línea base de reglas en F1 (0,864 frente a 0,580) "
        "y en ROC-AUC (0,948 frente a 0,873), sin perder sensibilidad de forma relevante y con una "
        "reducción sustancial de falsos positivos (de 29 a 5). La hipótesis H1 queda soportada. La "
        "diferencia no es trivial: el registro convencional, al marcar todo lote con una regla "
        "activada, termina señalando a casi todos los productores y pierde utilidad operativa, "
        "mientras que el modelo concentra la sospecha en un subconjunto manejable."
    )
    b.p(
        "RQ2 admite una respuesta matizada. Los tres modelos supervisados son estadísticamente "
        "indistinguibles en F1 sobre este conjunto, de modo que la elección no puede basarse solo en "
        "desempeño. El índice multicriterio privilegió XGBoost por su AUC, su velocidad y su "
        "explicabilidad exacta; el híbrido geoespacial obtuvo el AUC más alto (0,952) pero un F1 algo "
        "menor y mayor varianza entre particiones; el híbrido con Isolation Forest fue el más estable "
        "pero el más costoso en tiempo. H2 se cumple parcialmente: las variables geoambientales "
        "mejoran el ordenamiento probabilístico, aunque no la clasificación al umbral 0,5."
    )
    b.p(
        "RQ3 se responde con el orden de importancia de TreeSHAP y con la prevalencia de reglas: los "
        "factores documentales y de verificación dominan, seguidos por la pérdida de bosque distrital "
        "y el balance de cantidades. Este resultado dialoga con la literatura sobre calidad de datos: "
        "en cadenas con registros fragmentados, la señal más informativa no es la sofisticación del "
        "modelo sino la consistencia documental (Astill et al., 2019). RQ4 revela brechas concretas: "
        "la trazabilidad completa cae al 18,8 % cuando se exige vigencia documental, la transferencia "
        "de custodia se registra en apenas el 12,9 % de los lotes y el 31,6 % de los eventos carece de "
        "verificación."
    )

    b.h2("5.2 Comparación con la literatura")
    b.p(
        "Los resultados coinciden con las revisiones que sitúan la interoperabilidad y la calidad del "
        "dato como el cuello de botella de la trazabilidad (Kamilaris et al., 2019; Zhao et al., 2019) "
        "y difieren de los trabajos que privilegian la inmutabilidad como solución principal. La "
        "plataforma no implementa blockchain y, sin embargo, ofrece las propiedades que la literatura "
        "asocia a ella —integridad verificable, trazabilidad de operaciones y consulta por terceros— "
        "mediante una cadena de hashes y firmas HMAC. Esto es coherente con Pearson et al. (2019), "
        "quienes advierten que la tecnología distribuida no es imprescindible cuando el problema es de "
        "evidencia y no de confianza entre pares."
    )
    b.p(
        "En el plano ambiental, la evidencia es consistente con la literatura sobre deforestación: la "
        "pérdida de bosque distrital es un predictor relevante (Curtis et al., 2018), mientras que la "
        "proximidad a áreas protegidas resultó poco discriminante en este padrón porque la distancia "
        "media es de 148 km. Este hallazgo es metodológicamente importante: incluir una variable sin "
        "variabilidad suficiente no mejora el modelo y puede generar una falsa sensación de cobertura "
        "territorial. La literatura de teledetección ya advertía que la resolución y el rezago de las "
        "capas condicionan su utilidad para decisiones operativas (Hansen et al., 2013; Vancutsem et "
        "al., 2021)."
    )
    b.p(
        "Finalmente, el desempeño de Isolation Forest (F1 = 0,480) es un recordatorio de que los "
        "métodos no supervisados no sustituyen a las etiquetas cuando el fenómeno es contextual. La "
        "literatura de detección de anomalías lo anticipa (Liu et al., 2008); este estudio lo "
        "cuantifica en el dominio agroproductivo y muestra que un conjunto etiquetado, incluso "
        "pequeño y simulado, cambia el orden de magnitud del desempeño."
    )

    b.h2("5.3 Implicaciones")
    b.p(
        "**Teóricas.** El estudio contribuye a la discusión sobre trazabilidad como problema "
        "sociotécnico: la confianza no emerge de la tecnología de registro sino de la conjunción de "
        "evidencia verificable, explicabilidad y revisión humana. La distinción entre presencia y "
        "vigencia documental —que en este caso reduce la trazabilidad completa de 82 % a 18,8 %— "
        "aporta un matiz operativo que la literatura suele tratar de forma agregada."
    )
    b.p(
        "**Metodológicas.** El protocolo —línea base explícita, cinco modelos, pruebas pareadas, "
        "intervalos bootstrap y explicabilidad exacta— es replicable y puede adoptarse en estudios "
        "similares. La comparación contra reglas es especialmente relevante: sin ella, un F1 de 0,864 "
        "podría parecer moderado, cuando en realidad duplica la utilidad práctica del registro "
        "convencional."
    )
    b.p(
        "**Prácticas y de política.** Para un comprador o una autoridad, la plataforma ofrece un "
        "mecanismo de priorización con evidencia y trazabilidad de la decisión; para el productor, un "
        "canal de verificación que no expone su información comercial. La experiencia sugiere que la "
        "debida diligencia debe financiar la digitalización del eslabón primario —comercialización y "
        "transferencia son los eventos menos registrados— antes que nuevos estratos tecnológicos."
    )

    b.h2("5.4 Validez y limitaciones")
    b.p(
        "**Validez interna.** El riesgo de fuga de información se controló con un constructor único de "
        "características y con particiones estratificadas; sin embargo, las etiquetas provienen de un "
        "proceso latente que comparte variables con el modelo, de modo que el desempeño observado "
        "debe leerse como un límite superior optimista del método, no como su desempeño esperado en "
        "campo."
    )
    b.p(
        "**Validez externa.** El padrón es sintético y se concentra en diez departamentos del Perú, "
        "con una estructura de eventos homogénea. Los resultados no son extrapolables a otras "
        "geografías ni a cadenas con patrones de registro distintos. La ausencia de una variable de "
        "vegetación satelital (NDVI) y de geometrías oficiales de áreas protegidas limita la "
        "profundidad del componente ambiental."
    )
    b.p(
        "**Validez de constructo.** El riesgo ambiental se mide con una función explícita que combina "
        "tres componentes ponderados; otras ponderaciones producirían otra clasificación. El estudio "
        "no valida esa función contra una verdad de campo, porque no existe en el conjunto sintético. "
        "La trazabilidad, en cambio, se operacionaliza con una regla de negocio verificable "
        "(eventos + documentos vigentes), lo que reduce la ambigüedad."
    )
    b.p(
        "**Validez de conclusión estadística.** El tamaño de prueba (51 observaciones, 20 positivas) "
        "limita la potencia: con cinco particiones, el Wilcoxon apenas puede alcanzar significación y "
        "el McNemar entre los dos mejores no registra discordancias. Los intervalos bootstrap son "
        "amplios (F1 entre 0,735 y 0,958), lo que aconseja prudencia en la comparación fina entre "
        "modelos."
    )
    b.p(
        "Otras limitaciones merecen declararse: los documentos no tienen archivos adjuntos reales en "
        "el padrón de demostración; la distancia a áreas protegidas se calculó sobre centroides con "
        "buffer circular y no sobre geometrías oficiales; la base no utiliza PostGIS, aunque la "
        "migración correspondiente está preparada; y las fechas de los eventos, generadas en un "
        "rango amplio, producen una antigüedad media elevada que no refleja una operación real."
    )

    # ------------------------------------------------------------------
    # 6. Conclusiones
    # ------------------------------------------------------------------
    b.h1("6. Conclusiones")
    b.p(
        "La pregunta que motivó el estudio era si la integración de registros de lotes, "
        "geolocalización y capas ambientales permite identificar inconsistencias de trazabilidad con "
        "mayor eficacia que un registro convencional aislado. La respuesta es afirmativa en el marco "
        "del caso evaluado: el modelo integrado alcanzó un F1 de 0,864 frente a 0,580 de la línea base "
        "de reglas y redujo los falsos positivos de 29 a 5, con una diferencia estadísticamente "
        "significativa en la prueba de McNemar."
    )
    b.p(
        "Cuatro hallazgos resumen la contribución. Primero, la integración de fuentes heterogéneas "
        "—registros operativos, evidencia documental y capas ambientales— produce una señal de riesgo "
        "explicable y operativamente útil. Segundo, la selección de modelos no debe basarse en "
        "exactitud: los tres mejores empatan en F1 y se distinguen por AUC, estabilidad, costo e "
        "interpretabilidad. Tercero, la distinción entre presencia y vigencia documental es decisiva: "
        "aunque la cobertura documental media es alta, solo el 18,8 % de los lotes alcanza "
        "trazabilidad completa cuando se exige vigencia. Cuarto, la revisión humana no es un "
        "formalismo: la plataforma mantiene toda alerta en estado pendiente hasta que un revisor "
        "documenta su decisión, y esa decisión queda auditada."
    )
    b.p(
        "El alcance debe leerse con precisión. Los datos son sintéticos y las etiquetas provienen de "
        "un proceso latente, de modo que las cifras son ilustrativas y reproducibles, no evidencia "
        "empírica sobre explotaciones reales. La investigación futura debería replicar el protocolo "
        "con un piloto etiquetado por revisión experta, incorporar índices de vegetación por polígono "
        "y geometrías oficiales de áreas protegidas, y evaluar la concordancia entre revisores como "
        "medida de utilidad práctica de las explicaciones."
    )
    b.p(
        "Para la práctica, el mensaje es que la debida diligencia ambiental exige tres condiciones "
        "simultáneas: datos integrados, evidencia vigente y decisiones auditables. La tecnología por "
        "sí sola no garantiza que el origen declarado sea verdadero; sí puede hacer que la "
        "verificación sea más barata, más rápida y más defendible."
    )

    # ------------------------------------------------------------------
    # Declaraciones
    # ------------------------------------------------------------------
    b.h1("Declaraciones")
    b.p(
        "**Disponibilidad de datos y código.** El repositorio incluye el generador determinista del "
        "conjunto sintético, el artefacto del modelo con sus métricas, las figuras y los scripts de "
        "reproducción. Al no contener datos personales, el conjunto puede distribuirse con fines de "
        "verificación metodológica."
    )
    b.p(
        "**Conflicto de intereses.** El autor declara no tener conflictos de interés financieros ni "
        "personales que puedan influir en los resultados presentados."
    )
    b.p(
        "**Financiamiento.** Esta investigación no recibió financiamiento externo específico."
    )
    b.p(
        "**Contribución del autor.** El autor concibió el estudio, diseñó la arquitectura, implementó "
        "la plataforma, ejecutó los experimentos y redactó el manuscrito."
    )
    b.p(
        "**Uso de herramientas de inteligencia artificial.** Se utilizó asistencia de IA para la "
        "revisión de redacción y la generación de código de apoyo; el diseño experimental, la "
        "interpretación de resultados y las conclusiones son responsabilidad del autor. Ninguna "
        "referencia bibliográfica fue generada automáticamente sin verificación."
    )

    # ------------------------------------------------------------------
    # Referencias
    # ------------------------------------------------------------------
    b.h1("Referencias")
    b.references(
        [
            "Astill, J., Dara, R. A., Campbell, M., Farber, J. M., & Fraser, E. D. G. (2019). Transparency in food supply chains: A review of enabling technology solutions. *Trends in Food Science & Technology, 91*, 240–247. https://doi.org/10.1016/j.tifs.2019.07.024",
            "Breiman, L. (2001). Random forests. *Machine Learning, 45*(1), 5–32. https://doi.org/10.1023/A:1010933404324",
            "Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. En *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 785–794). ACM. https://doi.org/10.1145/2939672.2939785",
            "Curtis, P. G., Slay, C. M., Harris, N. L., Tyukavina, A., & Hansen, M. C. (2018). Classifying drivers of global forest loss. *Science, 361*(6407), 1108–1111. https://doi.org/10.1126/science.aau3445",
            "Demšar, J. (2006). Statistical comparisons of classifiers over multiple data sets. *Journal of Machine Learning Research, 7*, 1–30.",
            "Dietterich, T. G. (1998). Approximate statistical tests for comparing supervised classification learning algorithms. *Neural Computation, 10*(7), 1895–1923. https://doi.org/10.1162/089976698300017197",
            "Drusch, M., Del Bello, U., Carlier, S., Colin, O., Fernandez, V., Gascon, F., Hoersch, B., Isola, C., Laberinti, P., Martimort, P., Meygret, A., Spoto, F., Sy, O., Marchese, F., & Bargellini, P. (2012). Sentinel-2: ESA's optical high-resolution mission for GMES operational services. *Remote Sensing of Environment, 120*, 25–36. https://doi.org/10.1016/j.rse.2011.11.026",
            "Efron, B., & Tibshirani, R. J. (1993). *An introduction to the bootstrap*. Chapman & Hall.",
            "European Parliament and Council. (2023). Regulation (EU) 2023/1115 on the making available on the Union market and the export from the Union of certain commodities and products associated with deforestation and forest degradation. *Official Journal of the European Union*, L 150, 206–247.",
            "Friedman, M. (1940). A comparison of alternative tests of significance for the problem of *m* rankings. *The Annals of Mathematical Statistics, 11*(1), 86–92. https://doi.org/10.1214/aoms/1177731944",
            "Galvez, J. F., Mejuto, J. C., & Simal-Gandara, J. (2018). Future challenges on the use of blockchain for food traceability analysis. *TrAC Trends in Analytical Chemistry, 107*, 222–232. https://doi.org/10.1016/j.trac.2018.08.011",
            "Hansen, M. C., Potapov, P. V., Moore, R., Hancher, M., Turubanova, S. A., Tyukavina, A., Thau, D., Stehman, S. V., Goetz, S. J., Loveland, T. R., Kommareddy, A., Egorov, A., Chini, L., Justice, C. O., & Townshend, J. R. G. (2013). High-resolution global maps of 21st-century forest cover change. *Science, 342*(6160), 850–853. https://doi.org/10.1126/science.1244693",
            "Kamilaris, A., Fonts, A., & Prenafeta-Boldú, F. X. (2019). The rise of blockchain technology in agriculture and food supply chains. *Trends in Food Science & Technology, 91*, 640–652. https://doi.org/10.1016/j.tifs.2019.07.034",
            "Kshetri, N. (2018). Blockchain's roles in meeting key supply chain management objectives. *International Journal of Information Management, 39*, 80–89. https://doi.org/10.1016/j.ijinfomgt.2017.12.005",
            "Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation forest. En *Proceedings of the 8th IEEE International Conference on Data Mining* (pp. 413–422). IEEE. https://doi.org/10.1109/ICDM.2008.17",
            "Lundberg, S. M., & Lee, S.-I. (2017). A unified approach to interpreting model predictions. En *Advances in Neural Information Processing Systems 30* (pp. 4765–4774).",
            "Lundberg, S. M., Erion, G., Chen, H., DeGrave, A., Prutkin, J. M., Nair, B., Katz, R., Himmelfarb, J., Bansal, N., & Lee, S.-I. (2020). From local explanations to global understanding with explainable AI for trees. *Nature Machine Intelligence, 2*(1), 56–67. https://doi.org/10.1038/s42256-019-0138-9",
            "McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika, 12*(2), 153–157. https://doi.org/10.1007/BF02295996",
            "Ministerio del Ambiente. (2023). *GeoBosques: monitoreo de la cobertura de bosques y alertas tempranas de deforestación*. Programa Nacional de Conservación de Bosques para la Mitigación del Cambio Climático. https://geobosques.minam.gob.pe/",
            "Ministerio de Desarrollo Agrario y Riego. (2023). *Anuario estadístico de la producción agrícola 2022*. MIDAGRI.",
            "Molnar, C. (2022). *Interpretable machine learning: A guide for making black box models explainable* (2.ª ed.).",
            "Pearson, S., May, D., Leontidis, G., Swainson, M., Brewer, S., Bidaut, L., Frey, J. G., Parr, G., Maull, R., & Zisman, A. (2019). Are distributed ledger technologies the panacea for food traceability? *Global Food Security, 20*, 145–149. https://doi.org/10.1016/j.gfs.2019.02.002",
            "Ribeiro, M. T., Singh, S., & Guestrin, C. (2016). «Why should I trust you?»: Explaining the predictions of any classifier. En *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 1135–1144). ACM. https://doi.org/10.1145/2939672.2939778",
            "Saito, T., & Rehmsmeier, M. (2015). The precision-recall plot is more informative than the ROC plot when evaluating binary classifiers on imbalanced datasets. *PLOS ONE, 10*(3), e0118432. https://doi.org/10.1371/journal.pone.0118432",
            "Servicio Nacional de Áreas Naturales Protegidas por el Estado. (2023). *Sistema de información geográfica de las áreas naturales protegidas del Perú*. SERNANP. https://geo.sernanp.gob.pe/",
            "Vancutsem, C., Achard, F., Pekel, J.-F., Vieilledent, G., Carboni, S., Simonetti, D., Gallego, J., Aragão, L. E. O. C., & Nasi, R. (2021). Long-term (1990–2019) monitoring of forest cover changes in the humid tropics. *Science Advances, 7*(10), eabe1603. https://doi.org/10.1126/sciadv.abe1603",
            "Wilcoxon, F. (1945). Individual comparisons by ranking methods. *Biometrics Bulletin, 1*(6), 80–83. https://doi.org/10.2307/3001968",
            "Wilkinson, M. D., Dumontier, M., Aalbersberg, I. J., Appleton, G., Axton, M., Baak, A., … Mons, B. (2016). The FAIR Guiding Principles for scientific data management and stewardship. *Scientific Data, 3*, 160018. https://doi.org/10.1038/sdata.2016.18",
            "Wirth, R., & Hipp, J. (2000). CRISP-DM: Towards a standard process model for data mining. En *Proceedings of the 4th International Conference on the Practical Application of Knowledge Discovery and Data Mining* (pp. 29–39).",
            "Zhao, G., Liu, S., Lopez, C., Lu, H., Elgueta, S., Chen, H., & Boshkoska, B. M. (2019). Blockchain technology in agri-food value chain management: A synthesis of applications, challenges and future research directions. *Computers in Industry, 109*, 83–99. https://doi.org/10.1016/j.compind.2019.04.002",
        ]
    )

    return b.save(str(OUT))


if __name__ == "__main__":
    path = build()
    print("Documento generado:", path)
