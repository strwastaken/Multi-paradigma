import asyncio
import logging
import os
import socket
import sys
from dotenv import load_dotenv
from maintenance.backup import load_backup
from maintenance.render import RenderClient
from maintenance.replacer import Replacer

log = logging.getLogger("controller")


async def main(mode: str) -> None:
    lock = socket.socket()
    lock.bind(("127.0.0.1", 47123))  # egyszerre csak egy vezérlő futhat
    worker = Replacer(RenderClient(os.environ["RENDER_API_KEY"]))

    if mode == "recover":
        if os.getenv("ALLOW_RECOVERY") != "1":
            sys.exit("A helyreállításhoz ALLOW_RECOVERY=1 kell")
        data = load_backup(sys.argv[2])
        log.warning("Helyreállítás %s mentésből; a későbbi változások hiányozni fognak", data["created_at"])
        if worker.state.get("backup") != sys.argv[2] or worker.state.get("step") == "done":
            worker.save(step="freeze", request="recover", source_id=data["source_id"], backup=sys.argv[2],
                        new_id=None, create_sent=False, run_id=f"r{data['checksum'][:8]}")
        for step in ("freeze", "verify", "delete", "create", "restore", "switch", "unfreeze"):
            await getattr(worker, step)()
        worker.save(step="done")
        return

    while True:
        try:
            if worker.state.get("step", "done") != "done":
                if mode == "check":
                    log.warning("Félbeszakadt csere: %s", worker.state["step"])
                else:
                    await worker.replace(worker.state["request"])
            else:
                request = "manual" if mode == "replace" else await worker.check()
                if request and mode != "check":
                    await worker.replace(request)
                elif request:
                    log.warning("A csere esedékes")
        except Exception as error:
            log.error("Hiba: %s: %s", type(error).__name__, str(error).split("://")[0])
            if mode == "replace":
                sys.exit(1)
        if mode == "replace":
            return
        await asyncio.sleep(int(os.getenv("CHECK_SECONDS", "300")))


if __name__ == "__main__":
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler("maintenance.log")])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "check"))
    except KeyboardInterrupt:
        pass
