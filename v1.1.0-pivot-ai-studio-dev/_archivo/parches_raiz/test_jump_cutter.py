"""Test rapido del jump cutter."""
import asyncio, time, json, sys
sys.stdout.reconfigure(encoding='utf-8')

async def main():
    from auto_jump_cutter import run_jump_cutter
    print("Ejecutando Jump Cutter...")
    t0 = time.time()
    result = await run_jump_cutter(
        umbral_db=-14.0,
        min_silence=0.1,
        padding_in_frames=5,
        padding_out_frames=8
    )
    elapsed = time.time() - t0
    print(f"Tiempo total: {elapsed:.1f}s")
    print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    asyncio.run(main())

