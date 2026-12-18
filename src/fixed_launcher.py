import json
import os
import platform
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXTRACTED = ROOT / "tool.exe_extracted"
PYZ = EXTRACTED / "PYZ.pyz_extracted"
LOG = HERE / "fixed_launcher.log"


def configure_runtime():
    qt_bin = EXTRACTED / "PyQt5" / "Qt5" / "bin"
    qt_plugins = EXTRACTED / "PyQt5" / "Qt5" / "plugins"
    os.environ["PATH"] = os.pathsep.join(
        (str(qt_bin), str(EXTRACTED), os.environ.get("PATH", ""))
    )
    os.environ["QT_PLUGIN_PATH"] = str(qt_plugins)
    os.environ.setdefault(
        "QT_QPA_PLATFORM_PLUGIN_PATH", str(qt_plugins / "platforms")
    )
    sys.path[:0] = [str(HERE), str(EXTRACTED), str(PYZ)]
    sys._MEIPASS = str(EXTRACTED)
    os.chdir(EXTRACTED)
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(qt_bin))
        os.add_dll_directory(str(EXTRACTED))


def load_fixed_app():
    configure_runtime()
    import meccha_chameleon_tools as app
    from meccha_chameleon_tools import core, ui, updater
    from compat_ue584_v2 import apply

    apply(core, ui)
    updater.check_for_update = lambda *args, **kwargs: None
    app.MecchaESP = core.MecchaESP
    return app, core


def smoke(core):
    esp = core.MecchaESP()
    result = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "pid": esp.pm.process_id,
        "guobject_array": hex(esp.guobject_array),
        "fname_pool": hex(esp.fname_pool),
        "globals_ok": esp._globals_ok,
        "gengine": hex(esp.gengine),
        "offsets": esp.offsets,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    esp.pm.close_process()


def main():
    try:
        app, core = load_fixed_app()
        if "--smoke" in sys.argv:
            smoke(core)
            return
        app.main()
    except BaseException:
        LOG.write_text(traceback.format_exc(), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
