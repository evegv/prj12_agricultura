# Etiquetas reales de revisión experta (pendiente)

**Estado:** pendiente. No existe `real_labels.csv`; por eso el modelo tabular actual usa
etiquetas demostrativas y sus métricas no son evidencia científica.

Para habilitar el entrenamiento con etiquetas reales, copiar
`real_labels.csv.example` como `real_labels.csv` y completarlo siguiendo estas reglas:

| Columna | Obligatoria | Descripción |
|---|---|---|
| `plot_id` | Sí | Entero que coincide con `plots.id` del dataset activo. |
| `inconsistencia` | Sí | `0`/`1`, `consistente`/`inconsistente` o equivalente booleano. |
| `revisado_por` | No | Responsable de la revisión experta. |
| `revisado_at` | No | Fecha ISO 8601 de la revisión. |
| `evidencia` | No | Referencia al soporte documental de la decisión. |

Validaciones aplicadas por `app.ml.labels`:

- columnas obligatorias presentes;
- `plot_id` entero, sin duplicados;
- dominio binario y presencia de ambas clases;
- cobertura total: cada lote del dataset debe estar etiquetado y cada etiqueta debe
  corresponder a un lote presente.

Si el archivo existe pero falla alguna validación, el entrenamiento **falla**: no hay
retorno silencioso a etiquetas sintéticas. Para exigir esta condición explícitamente:

```powershell
python -m app.ml.train --require-real-labels
```

La partición queda registrada en `split_indices.json` cuando se ejecuta un entrenamiento.
La proporción objetivo es 70/15/15; la efectiva se documenta si un bloque temporal o un
grupo es indivisible. El 15 % de prueba se evalúa sólo después de fijar el modelo con
entrenamiento + validación.
