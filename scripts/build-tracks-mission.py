"""Build a separate passive-tracking mission from an existing Growler .miz."""
import argparse
import copy
import math
from pathlib import Path
from zipfile import ZipFile

from lupa.lua51 import LuaRuntime, lua_type


ROOT = Path(__file__).resolve().parents[1]


def read_table(value):
    if lua_type(value) == 'table':
        return {key: read_table(item) for key, item in value.items()}
    return value


def as_lua(value):
    if isinstance(value, dict):
        return '{' + ','.join(f'[{as_lua(key)}]={as_lua(item)}' for key, item in value.items()) + '}'
    if isinstance(value, str):
        value = value.replace('\\', '\\\\').replace('"', '\\"')
        value = value.replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')
        return '"' + value + '"'
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)) and math.isfinite(value):
        return repr(value)
    raise ValueError(f'Unsupported mission value {type(value).__name__}')


def configure(mission):
    if mission.get('theatre') != 'MarianaIslands':
        raise ValueError('Use the existing Marianas Growler test mission as template')
    clients = []
    for country in mission['coalition']['blue']['country'].values():
        for group in country.get('plane', {}).get('group', {}).values():
            units = list(group['units'].values())
            if not any(unit.get('name', '').startswith('[EA-18G]') and unit.get('skill') == 'Client' for unit in units):
                continue
            start = group['route']['points'][1]
            finish = copy.deepcopy(start)
            finish.update(x=start['x'] + 35000, y=start['y'], ETA=0, ETA_locked=False,
                          name='ESM CROSSING BASELINE', task=dict(id='ComboTask', params=dict(tasks={})))
            group['route']['points'] = {1: start, 2: finish}
            for unit in units:
                unit.update(heading=0, psi=0)
                clients.append(f"{unit['name']} ({unit['type']})")
    if not clients:
        raise ValueError('Template has no eligible Growler-named client slots')
    return clients


def build(template, output):
    if template.resolve() == output.resolve():
        raise ValueError('Use a separate output filename')
    lua = LuaRuntime()
    load = lua.eval('''function(source, name)
        local sandbox = {}
        setfenv(assert(loadstring(source)), sandbox)()
        return sandbox[name]
    end''')
    payload = (ROOT / 'dcs/Growler_AEA_Script.lua').read_bytes()
    lua.eval('function(s) return assert(loadstring(s)) end')(payload.decode('utf-8-sig'))
    with ZipFile(template) as source:
        script_entries = [name for name in source.namelist() if name.endswith('/Growler_AEA_Script.lua')]
        if len(script_entries) != 1 or len(source.namelist()) != len(set(source.namelist())):
            raise ValueError('Template must contain one integrated mission script and no duplicate members')
        mission = read_table(load(source.read('mission').decode('utf-8-sig'), 'mission'))
        clients = configure(mission)
        dictionary = read_table(load(source.read('l10n/DEFAULT/dictionary').decode('utf-8-sig'), 'dictionary'))
        dictionary[mission['sortie']] = 'Marianas Growler Tracks'
        dictionary[mission['descriptionText']] = (
            'Passive local AoA track test. Slots: ' + ', '.join(clients) + '. '
            'Keep TX OFF initially. Open HSD with Ctrl+Shift+J. Fly the northbound 35 km route leg '
            'at the starting altitude to build a crossing baseline against the existing SA-10 radars. '
            'Expect bearing-only contacts first, then estimated centres and amber uncertainty ellipses '
            'when geometry supports a fix. Check EXPAND, heading-up, mouse selection and readability. '
            'Each pilot has a local track picture. Cooperative fusion and TDOA are future work. '
            'Quality does not control jamming effects in this build.')
        replacements = {'mission': ('mission = ' + as_lua(mission)).encode('utf-8'),
                        'l10n/DEFAULT/dictionary': ('dictionary = ' + as_lua(dictionary)).encode('utf-8'),
                        script_entries[0]: payload}
        # Validate the generated mission table before creating the archive.
        load(replacements['mission'].decode('utf-8'), 'mission')
        output.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(output, 'x') as target:
            for entry in source.infolist():
                target.writestr(entry, replacements.get(entry.filename, source.read(entry.filename)))
    with ZipFile(output) as target:
        if target.testzip() is not None or target.read(script_entries[0]) != payload:
            raise ValueError('Generated mission verification failed')
    return clients


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('template', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    clients = build(args.template, args.output)
    print(args.output.resolve())
    print('Client slots ' + ', '.join(clients))


if __name__ == '__main__':
    main()
