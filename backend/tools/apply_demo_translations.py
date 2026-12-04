"""Aplica a un JSON de demo ya publicado SOLO las traducciones nuevas de un export regenerado.

Propósito: refrescar los textos en español de una demo estática (p. ej. web/public/demo/2024-canada.json)
con el traductor actual, sin cambiar nada más (frames, meta, cronología, torre, estrategia).

Entradas:
  --original      JSON de demo actual (se copia).
  --regenerated   Salida de `export_demo` generada OFFLINE con el código actual.
  --out           Fichero de salida (no puede ser el mismo que --original).

ÚNICOS campos que puede modificar (índice a índice, solo donde difieren):
  - race_control[i].message_es
  - alerts[i].text
Todo lo demás queda byte a byte igual al original (mismo orden de claves y misma serialización que
el exportador: json.dumps(doc, separators=(",", ":"), allow_nan=False, ensure_ascii=False)).

Verificaciones (si falla cualquiera: código de salida != 0 y NO se escribe nada):
  - el original se reserializa byte a byte idéntico;
  - mismos recuentos de frames, alerts y race_control en original y regenerado;
  - version, meta (incluidos generated_at y event), columns, drivers y frames idénticos al original;
  - en cada alert y race_control, todas las claves salvo el campo permitido son idénticas;
  - ninguna clave `finished` en las sesiones de los frames de la salida;
  - textos nuevos no vacíos; se informa del número de entradas cambiadas.

Cómo reproducir (desde la raíz del repo, con el venv):
  1) Exportación offline a un directorio temporal (sin red; usa solo data/cache/openf1/):
     .venv/Scripts/python.exe -m backend.tools.export_demo_offline --year 2024 --country Canada --out <tmp>/2024-canada.json
  2) Aplicar traducciones:
     .venv/Scripts/python.exe -m backend.tools.apply_demo_translations \\
         --original web/public/demo/2024-canada.json --regenerated <tmp>/2024-canada.json --out <tmp>/patched.json
  3) Revisar y copiar <tmp>/patched.json sobre web/public/demo/2024-canada.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def dump(doc) -> str:
    return json.dumps(doc, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


class Abort(Exception):
    pass


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise Abort(msg)


def apply(original_bytes: bytes, regenerated_bytes: bytes) -> tuple:
    orig = json.loads(original_bytes.decode("utf-8"))
    regen = json.loads(regenerated_bytes.decode("utf-8"))
    check(dump(orig).encode("utf-8") == original_bytes,
          "el original no se reserializa byte a byte idéntico")
    for k in ("version", "columns", "drivers"):
        check(orig[k] == regen[k], f"'{k}' difiere entre original y regenerado")
    for k in ("frames", "alerts", "race_control"):
        check(len(orig[k]) == len(regen[k]), f"recuento distinto en '{k}': {len(orig[k])} vs {len(regen[k])}")

    out = json.loads(original_bytes.decode("utf-8"))
    changed = {"race_control.message_es": 0, "alerts.text": 0}
    for section, field, label in (("race_control", "message_es", "race_control.message_es"),
                                  ("alerts", "text", "alerts.text")):
        for i, (o, r) in enumerate(zip(orig[section], regen[section])):
            check(set(o) | {field} == set(r) | {field}, f"{section}[{i}]: claves distintas")
            for k in o:
                if k != field:
                    check(o[k] == r[k], f"{section}[{i}].{k} difiere (no es campo permitido)")
            new = r.get(field)
            if new != o.get(field):
                check(isinstance(new, str) and new.strip() != "", f"{section}[{i}].{field} nuevo vacío")
                out[section][i][field] = new
                changed[label] += 1

    # Comprobaciones sobre el resultado: lo único distinto es lo permitido.
    for k in ("version", "meta", "columns", "drivers", "frames"):
        check(out[k] == orig[k], f"'{k}' ha cambiado en la salida")
    check(list(out) == list(orig), "orden de claves de primer nivel alterado")
    check(not any("finished" in (f["session"] or {}) for f in out["frames"]),
          "la salida contiene 'finished' en frames[].session")
    for section, field in (("race_control", "message_es"), ("alerts", "text")):
        for i, (o, n) in enumerate(zip(orig[section], out[section])):
            check({k: v for k, v in o.items() if k != field} == {k: v for k, v in n.items() if k != field},
                  f"{section}[{i}]: cambió algo distinto de {field}")
    return dump(out), changed, orig


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Aplica solo traducciones de un export regenerado a una demo.")
    ap.add_argument("--original", required=True)
    ap.add_argument("--regenerated", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        check(Path(a.out).resolve() != Path(a.original).resolve(), "--out no puede ser igual a --original")
        text, changed, orig = apply(Path(a.original).read_bytes(), Path(a.regenerated).read_bytes())
    except Abort as e:
        print(f"ABORTADO: {e}", file=sys.stderr)
        return 1
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_bytes(text.encode("utf-8"))
    print(f"OK {a.out}: frames={len(orig['frames'])} alerts={len(orig['alerts'])} "
          f"race_control={len(orig['race_control'])}; cambiados: "
          f"race_control.message_es={changed['race_control.message_es']}, alerts.text={changed['alerts.text']}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
