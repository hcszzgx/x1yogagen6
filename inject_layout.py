#!/usr/bin/env python3
# 在 AppleALC 源码根目录运行
# 1) 合并 layout28：麦克风取自 layout13，扬声器/耳机取自 layout11（X1 Yoga Gen6 / ALC287）
# 2) 瘦身：删除 ALC287 以外的所有 codec 目录；ALC287 内只保留 11/13/21/28 四个 layout
#    （11/13/21 保留作 alcid 快速回退用，28 为最终方案）
import plistlib, re, shutil, copy, os, glob

BASE = 'Resources/ALC287'
KEEP_IDS = {11, 13, 21, 28}          # ALC287 内保留的 layout-id
KEEP_CODEC = 'ALC287'                # 保留的 codec 目录

def load_bare(path):
    """AppleALC layout/platforms 是无 plist 头的裸 <dict>"""
    t = open(path, encoding='utf-8').read()
    w = '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">' + t + '</plist>'
    return plistlib.loads(w.encode())

def dump_bare(d, path):
    """存回裸 <dict> 格式"""
    x = plistlib.dumps(d, fmt=plistlib.FMT_XML, sort_keys=False).decode('utf-8')
    x = re.sub(r'^<\?xml[^>]*\?>\s*\n?', '', x)
    x = re.sub(r'^<!DOCTYPE[^>]*>\s*\n?', '', x)
    x = re.sub(r'^<plist[^>]*>\s*\n?', '', x)
    x = re.sub(r'</plist>\s*\n?$', '', x)
    open(path, 'w', encoding='utf-8').write(x)

# --- 1) layout28.xml：13 基底(麦克风可用, PathMapID=212) + 11 的扬声器/耳机描述 ---
d13 = load_bare(f'{BASE}/layout13.xml')
d11 = load_bare(f'{BASE}/layout11.xml')
p13, p11 = d13['PathMapRef'][0], d11['PathMapRef'][0]
p13['Headphone']  = p11['Headphone']    # 11: 完整耳机配置
p13['IntSpeaker'] = p11['IntSpeaker']   # 11: 完整扬声器配置+DSP（13 是空的->被当耳机推）
d13['LayoutID'] = 28
dump_bare(d13, f'{BASE}/layout28.xml')
print("  [1/5] layout28.xml 已生成 (麦克风=13, 扬声器/耳机=11)")

# --- 2) Platforms28.xml：用 13 的(路径最全: 0x12内麦/0x14扬声器/0x21耳机, PathMapID=212) ---
shutil.copyfile(f'{BASE}/Platforms13.xml', f'{BASE}/Platforms28.xml')
print("  [2/5] Platforms28.xml 已生成 (来自 Platforms13)")

# --- 3) codec Info.plist：注册 28，并清理 ALC287 内不保留的 layout 注册 ---
ci = plistlib.load(open(f'{BASE}/Info.plist','rb'))
if not any(x.get('Id') == 28 for x in ci['Files']['Layouts']):
    ci['Files']['Layouts'].append({'Id': 28, 'Path': 'layout28.xml.zlib',
        'Comment': 'X1 Yoga Gen6: mic from layout13 + speaker from layout11'})
if not any(x.get('Id') == 28 for x in ci['Files']['Platforms']):
    ci['Files']['Platforms'].append({'Id': 28, 'Path': 'Platforms28.xml.zlib',
        'Comment': 'X1 Yoga Gen6: mic from layout13 + speaker from layout11'})
ci['Files']['Layouts']   = [x for x in ci['Files']['Layouts']   if x.get('Id') in KEEP_IDS]
ci['Files']['Platforms'] = [x for x in ci['Files']['Platforms'] if x.get('Id') in KEEP_IDS]
plistlib.dump(ci, open(f'{BASE}/Info.plist','wb'))
print(f"  [3/5] Info.plist 已注册 28，只保留 layout {sorted(KEEP_IDS)} 的注册")

# --- 4) 删除 ALC287 内不保留的 layout/platforms 文件 ---
removed = 0
for f in glob.glob(f'{BASE}/layout*.xml') + glob.glob(f'{BASE}/Platforms*.xml'):
    m = re.search(r'(layout|Platforms)(\d+)\.xml$', f)
    if m and int(m.group(2)) not in KEEP_IDS:
        os.remove(f); removed += 1
print(f"  [4/5] ALC287 内已删除 {removed} 个多余 layout/platforms 文件")

# --- 5) 瘦身：删除其他所有 codec 目录 + PinConfigs 里无关条目 ---
rdir = 'Resources'
kept = []
for d in os.listdir(rdir):
    full = os.path.join(rdir, d)
    if d == 'PinConfigs.kext':
        continue
    if os.path.isdir(full):
        if d == KEEP_CODEC:
            kept.append(d)
        else:
            shutil.rmtree(full)
print(f"  [5/5] codec 目录只保留: {kept} (其余已删除)")

pc_path = 'Resources/PinConfigs.kext/Contents/Info.plist'
pc = plistlib.load(open(pc_path,'rb'))
arr = pc['IOKitPersonalities']['as.vit9696.AppleALC']['HDAConfigDefault']
alc287 = [e for e in arr if e.get('CodecID') == 283902599]
src13 = [e for e in alc287 if e.get('LayoutID') == 13]
assert src13, "未找到 ALC287 layout13 的 pinconfig 条目"
if not any(e.get('LayoutID') == 28 for e in alc287):
    e28 = copy.deepcopy(src13[0])
    e28['LayoutID'] = 28
    alc287.append(e28)
alc287 = [e for e in alc287 if e.get('LayoutID') in KEEP_IDS]
pc['IOKitPersonalities']['as.vit9696.AppleALC']['HDAConfigDefault'] = alc287
plistlib.dump(pc, open(pc_path,'wb'))
print(f"  PinConfigs: 只保留 ALC287 的 layout {sorted(KEEP_IDS)} 条目 (共 {len(alc287)} 条)")

print("\n注入+瘦身完成，可以编译了。")
