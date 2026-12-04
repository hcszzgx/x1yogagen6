
#!/usr/bin/env python3
# 在 AppleALC 源码根目录运行
# layout28 v2（X1 Yoga Gen6 / ALC287）：
#   - 扬声器走 0x17 功放节点（layout11 实测响），麦克风走 0x12（layout13 实测能用）
#   - PinConfigs28 = layout11 全部 verb + layout13 的 0x12 内麦 verb
#   - Platforms28  = Platforms11(0x17 输出路径, PathMapID=287) + Platforms13 的 0x12 内麦输入组
#   - layout28.xml = 13 基底(Mic 可用) + 11 的 IntSpeaker/Headphone 描述, PathMapID=287
#   - 瘦身：删除 ALC287 以外的所有 codec 目录；ALC287 内只保留 11/13/21/28
import plistlib, re, shutil, copy, os, glob

BASE = 'Resources/ALC287'
KEEP_IDS = {11, 13, 21, 28}
KEEP_CODEC = 'ALC287'
SPK_NID   = 0x17   # 喇叭功放节点（11 用它，实测响）
MIC_NID   = 0x12   # 内置麦克风节点（13 用它，实测能用）

def load_bare(path):
    """AppleALC layout/platforms 是无 plist 头的裸 <dict>"""
    t = open(path, encoding='utf-8').read()
    w = '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">' + t + '</plist>'
    return plistlib.loads(w.encode())

def dump_bare(d, path):
    x = plistlib.dumps(d, fmt=plistlib.FMT_XML, sort_keys=False).decode('utf-8')
    x = re.sub(r'^<\?xml[^>]*\?>\s*\n?', '', x)
    x = re.sub(r'^<!DOCTYPE[^>]*>\s*\n?', '', x)
    x = re.sub(r'^<plist[^>]*>\s*\n?', '', x)
    x = re.sub(r'</plist>\s*\n?$', '', x)
    open(path, 'w', encoding='utf-8').write(x)

def verb_nid(b4):
    """ConfigData 每4字节一条 verb, NID = ((b0&0xf)<<4)|(b1>>4)"""
    return ((b4[0] & 0xf) << 4) | (b4[1] >> 4)

# --- 1) layout28.xml：13 基底(Mic) + 11 的扬声器/耳机描述, PathMapID 改为 287 ---
d13 = load_bare(f'{BASE}/layout13.xml')
d11 = load_bare(f'{BASE}/layout11.xml')
p13, p11 = d13['PathMapRef'][0], d11['PathMapRef'][0]
p13['Headphone']  = p11['Headphone']
p13['IntSpeaker'] = p11['IntSpeaker']
d13['LayoutID'] = 28
p13['PathMapID'] = 287          # 必须与 Platforms28 的 PathMapID 一致
dump_bare(d13, f'{BASE}/layout28.xml')
print("  [1/5] layout28.xml 已生成 (Mic=13, Speaker/HP=11, PathMapID=287)")

# --- 2) Platforms28.xml：Platforms11 为基底(0x17 输出路径) + 13 的 0x12 内麦输入组 ---
plat11 = load_bare(f'{BASE}/Platforms11.xml')
plat13 = load_bare(f'{BASE}/Platforms13.xml')
pm11 = next(p for p in plat11['PathMaps'] if p['PathMapID'] == 287)
pm13 = next(p for p in plat13['PathMaps'] if p['PathMapID'] == 212)
mic_group = copy.deepcopy(pm13['PathMap'][0])   # 组0: N8->N35->N18(0x12 内麦)
pm11['PathMap'].insert(0, mic_group)            # 输入路径放最前(与13布局一致)
dump_bare(plat11, f'{BASE}/Platforms28.xml')
print("  [2/5] Platforms28.xml 已生成 (0x17 输出 + 0x12 内麦输入, PathMapID=287)")

# --- 3) codec Info.plist：注册 28，清理不保留的 layout 注册 ---
ci = plistlib.load(open(f'{BASE}/Info.plist','rb'))
if not any(x.get('Id') == 28 for x in ci['Files']['Layouts']):
    ci['Files']['Layouts'].append({'Id': 28, 'Path': 'layout28.xml.zlib',
        'Comment': 'X1 Yoga Gen6: spk 0x17 from layout11 + mic 0x12 from layout13'})
if not any(x.get('Id') == 28 for x in ci['Files']['Platforms']):
    ci['Files']['Platforms'].append({'Id': 28, 'Path': 'Platforms28.xml.zlib',
        'Comment': 'X1 Yoga Gen6: spk 0x17 from layout11 + mic 0x12 from layout13'})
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

# --- 5) PinConfigs：layout28 = 11 全部 verb + 13 的 0x12 内麦 verb；并瘦身 ---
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
e11 = next((copy.deepcopy(e) for e in alc287 if e.get('LayoutID') == 11), None)
e13 = next((copy.deepcopy(e) for e in alc287 if e.get('LayoutID') == 13), None)
assert e11 and e13, "未找到 ALC287 layout11/13 的 pinconfig 条目"

# 提取 13 的 0x12 内麦 4 字节 verb 段
mic_verbs = b''.join(e13['ConfigData'][i:i+4]
                     for i in range(0, len(e13['ConfigData']), 4)
                     if verb_nid(e13['ConfigData'][i:i+4]) == MIC_NID)
assert len(mic_verbs) == 16, f"0x12 内麦 verb 应为4条16字节, 实得 {len(mic_verbs)}"

# layout28 条目 = 11 为基底(0x17 喇叭/0x21 耳机/0x19 + WakeConfigData) + 0x12 内麦
# 注意: e11 已是 deepcopy, 防止原位覆盖导致 layout 11 条目丢失
n11_verbs = len(e11['ConfigData']) // 4
e28 = e11
e28['LayoutID'] = 28
e28['ConfigData'] = mic_verbs + e11['ConfigData']
e28['Comment'] = 'X1 Yoga Gen6: spk 0x17/HP from layout11 + mic 0x12 from layout13'
if not any(e.get('LayoutID') == 28 for e in alc287):
    alc287.append(e28)
else:
    for i, e in enumerate(alc287):
        if e.get('LayoutID') == 28:
            alc287[i] = e28
alc287 = [e for e in alc287 if e.get('LayoutID') in KEEP_IDS]
pc['IOKitPersonalities']['as.vit9696.AppleALC']['HDAConfigDefault'] = alc287
plistlib.dump(pc, open(pc_path,'wb'))
print(f"  PinConfigs28: 11 verb({n11_verbs}条) + 0x12 内麦(4条) "
      f"= 共 {len(e28['ConfigData'])//4} 条; 只保留 layout {sorted(KEEP_IDS)}")

print("\n注入+瘦身完成（v2: 喇叭走0x17），可以编译了。")

