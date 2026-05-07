#!/usr/bin/env python3
"""
scripts/setup.py
================
Script maestro de inicialización del sistema CV Simulator.
Ejecuta todos los pasos de setup en el orden correcto.

Uso:
    docker compose exec api python scripts/setup.py
    docker compose exec api python scripts/setup.py --skip-cvs  (sin generar CVs sintéticos)
"""

import argparse
import subprocess
import sys
from pathlib import Path


def run_step(step_name: str, cmd: list[str]) -> bool:
    """Ejecuta un paso y retorna True si fue exitoso."""
    print(f"\n{'='*60}")
    print(f"▶️  {step_name}")
    print(f"{'='*60}")
    result = subprocess.run(cmd, cwd=str(Path(__file__).parent.parent / "api"))
    if result.returncode != 0:
        print(f"❌ FALLÓ: {step_name}")
        return False
    print(f"✅ COMPLETADO: {step_name}")
    return True


def main():
    parser = argparse.ArgumentParser(description="CV Simulator — Setup completo")
    parser.add_argument("--skip-cvs", action="store_true", help="Omitir generación de CVs sintéticos")
    parser.add_argument("--cv-count", type=int, default=2, help="CVs por combinación rol/nivel/calidad (default: 2)")
    args = parser.parse_args()

    print("\n🚀 CV SIMULATOR — INICIALIZACIÓN COMPLETA")
    print("=" * 60)

    steps_passed = 0
    steps_total  = 0

    # ── Paso 1: Migraciones de base de datos ──────────────────────
    steps_total += 1
    if run_step("Ejecutar migraciones Alembic", ["python", "-m", "alembic", "upgrade", "head"]):
        steps_passed += 1
    else:
        print("\n❌ Fallo crítico en migraciones. Verifica que PostgreSQL esté corriendo.")
        sys.exit(1)

    # ── Paso 2: Seed del diccionario de skills ────────────────────
    steps_total += 1
    if run_step("Cargar Skill Dictionary (500+ skills)", ["python", "../scripts/seed_skills.py"]):
        steps_passed += 1

    # ── Paso 3: Cargar dataset de ofertas laborales ───────────────
    steps_total += 1
    if run_step("Cargar dataset de 50 ofertas laborales", ["python", "../scripts/load_jobs.py"]):
        steps_passed += 1

    # ── Paso 4: Generar embeddings en Qdrant ──────────────────────
    steps_total += 1
    if run_step("Generar embeddings e indexar en Qdrant", ["python", "../scripts/embed_jobs.py"]):
        steps_passed += 1

    # ── Paso 5: Generar CVs sintéticos (opcional) ─────────────────
    if not args.skip_cvs:
        steps_total += 1
        print(f"\n{'='*60}")
        print(f"▶️  Generar CVs Sintéticos (modo rápido: {args.cv_count} por combinación)")
        print(f"   Total estimado: {args.cv_count * 6 * 3 * 5} CVs = {args.cv_count} × 6 roles × 3 niveles × 5 calidades")
        print(f"{'='*60}")
        result = subprocess.run([
            "python", "../scripts/generate_synthetic_cvs.py",
            "--all", f"--count={args.cv_count}"
        ])
        if result.returncode == 0:
            steps_passed += 1
            print("✅ COMPLETADO: CVs Sintéticos generados")
        else:
            print("⚠️  CVs sintéticos fallaron (posible problema con GROQ_API_KEY)")

    # ── Resumen ───────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"🎉 SETUP COMPLETADO: {steps_passed}/{steps_total} pasos exitosos")
    print(f"{'='*60}")

    if steps_passed == steps_total:
        print("\n✅ Sistema listo para desarrollo.")
        print("   → API:      http://localhost:8000")
        print("   → Docs:     http://localhost:8000/docs")
        print("   → Qdrant:   http://localhost:6333/dashboard")
        print("   → MinIO:    http://localhost:9001")
    else:
        print(f"\n⚠️  {steps_total - steps_passed} pasos fallaron. Revisa los errores arriba.")


if __name__ == "__main__":
    main()
