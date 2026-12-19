"""Command-line helpers.

  python -m voiceey.cli download hin ben eng   # download offline packs
  python -m voiceey.cli list                   # show installed packs
  python -m voiceey.cli refresh                # refresh language/voice lists
"""
import asyncio
import sys

from . import catalog, mms


async def _download(ids: list[str]) -> int:
    failed = 0
    for pack in ids:
        if mms.is_installed(pack):
            print(f"  {pack}: already installed")
            continue
        task = asyncio.create_task(mms.download(pack))
        while not task.done():
            p = mms.progress.get(pack, {})
            if p.get("total"):
                print(f"\r  {pack}: {p['done'] / 1048576:6.1f} / {p['total'] / 1048576:.1f} MB",
                      end="", flush=True)
            await asyncio.sleep(0.5)
        p = mms.progress.get(pack, {})
        if p.get("state") == "done":
            print(f"\r  {pack}: done{' ' * 30}")
        else:
            failed += 1
            print(f"\r  {pack}: FAILED - {p.get('error')}")
    return failed


def main(argv: list[str]) -> int:
    cmd, args = (argv[0], argv[1:]) if argv else ("help", [])
    if cmd == "download" and args:
        return 1 if asyncio.run(_download(args)) else 0
    if cmd == "list":
        for pack in sorted(mms.installed()):
            print(pack)
        return 0
    if cmd == "refresh":
        print("offline languages:", catalog.refresh_mms_list())
        print("online voices:", asyncio.run(catalog.refresh_edge_voices()))
        return 0
    print(__doc__)
    return 0 if cmd == "help" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
