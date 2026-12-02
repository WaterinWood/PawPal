"""Build translations/zh/LC_MESSAGES/messages.{po,mo} from zh_strings.py.

    venv/bin/python translations/build.py

Prints any strings the app uses that still have no Chinese translation.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from babel.messages.catalog import Catalog  # noqa: E402
from babel.messages.mofile import write_mo  # noqa: E402
from babel.messages.pofile import write_po  # noqa: E402

from zh_strings import ZH as _UI  # noqa: E402
from safety_zh import SAFETY_ZH  # noqa: E402
from zh_more import ZH_MORE  # noqa: E402
from zh_signals import ZH_SIGNALS  # noqa: E402
from zh_clinics import ZH_CLINICS  # noqa: E402


def _merged():
    """UI strings + Safety Center items (msgids are the English texts from safety_data)."""
    from app.services.safety_data import ITEMS
    out = dict(_UI)
    out.update(ZH_MORE)
    out.update(ZH_SIGNALS)
    out.update(ZH_CLINICS)
    for item in ITEMS:
        if item['name'] not in SAFETY_ZH:
            continue
        name, why, todo = SAFETY_ZH[item['name']]
        out[item['name']] = name
        out[item['why']] = why
        if item['todo'] and todo:
            out[item['todo']] = todo
    return out


def main():
    from dotenv import load_dotenv
    load_dotenv()
    from app import create_app
    create_app()
    ZH = _merged()
    import collect
    needed = collect.all_ids()
    missing = [s for s in needed if s not in ZH]

    cat = Catalog(locale='zh', project='PawPal', charset='utf-8')
    for msgid, msgstr in ZH.items():
        cat.add(msgid, msgstr, flags=('python-format',) if '%(' in msgid else ())
    out = os.path.join(HERE, 'zh', 'LC_MESSAGES')
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'messages.po'), 'wb') as f:
        write_po(f, cat, width=0)
    with open(os.path.join(out, 'messages.mo'), 'wb') as f:
        write_mo(f, cat)
    print(f'{len(ZH)} strings written; {len(needed) - len(missing)}/{len(needed)} used strings translated')
    for s in missing:
        print('  MISSING:', s)


if __name__ == '__main__':
    main()
