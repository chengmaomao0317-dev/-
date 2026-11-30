#!/usr/bin/env python3
"""活動成效統計 雲端化工具（給 Claude 用）

用法（在專案資料夾執行）：
  python3 tools/build_cloud.py data      從 lalueur_campaign.html 內嵌的 RAW / YQ_RAW / PROD_RAW
                                         產生 campaign_data.js（遷移來源＋報表備援）
  python3 tools/build_cloud.py test      產生 campaign_test.html（改讀 Firestore 的測試版）
  python3 tools/build_cloud.py official  正式切換：把 lalueur_campaign.html 本身改成讀 Firestore
                                         （會先自動做一次 data，確保備援檔是最新的）

原理：三個資料陣列換成 `const RAW=window.__CAMP.RAW;`，原本的主程式改成
<script type="text/plain" id="camp-main">，等載入器從 Firestore 讀完資料後才執行，
所以原本的計算和畫面程式完全不用改。
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'lalueur_campaign.html')
DATA_JS = os.path.join(ROOT, 'campaign_data.js')
TEST_HTML = os.path.join(ROOT, 'campaign_test.html')
ARRAYS = ['RAW', 'YQ_RAW', 'PROD_RAW']
MAIN_MARK = '<script type="text/plain" id="camp-main">'


def match_end(s, i):
    """s[i] 是 '['，回傳對應 ']' 的位置（略過字串與註解）"""
    depth = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in '"\'`':
            q = c
            i += 1
            while s[i] != q:
                if s[i] == '\\':
                    i += 1
                i += 1
        elif c == '/' and s[i + 1] == '/':
            i = s.index('\n', i)
            continue
        elif c == '/' and s[i + 1] == '*':
            i = s.index('*/', i) + 1
        elif c in '[{':
            depth += 1
        elif c in ']}':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError('找不到陣列結尾')


def strip_comments(s):
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c in '"\'':
            q, j = c, i + 1
            while s[j] != q:
                if s[j] == '\\':
                    j += 1
                j += 1
            out.append(s[i:j + 1]); i = j + 1; continue
        if s.startswith('//', i):
            i = s.index('\n', i); continue
        if s.startswith('/*', i):
            i = s.index('*/', i) + 2; continue
        out.append(c); i += 1
    return ''.join(out)


def find_array(src, name):
    key = 'const %s=' % name
    idx = src.find(key)
    if idx < 0 or src.find(key, idx + 1) >= 0:
        raise ValueError('%s 找不到或出現不只一次' % name)
    b = idx + len(key)
    e = match_end(src, b)
    after = e + 1
    if src[after:after + 1] == ';':
        after += 1
    lit = strip_comments(src[b:e + 1])
    lit = re.sub(r',(\s*[\]}])', r'\1', lit)
    return idx, after, json.loads(lit)


def read_src():
    with open(SRC, encoding='utf-8') as f:
        return f.read()


def cmd_data():
    src = read_src()
    if MAIN_MARK in src:
        sys.exit('lalueur_campaign.html 已經是 Firestore 版，裡面沒有資料可以匯出。')
    data = {n: find_array(src, n)[2] for n in ARRAYS}
    lines = ['// 自動產生（tools/build_cloud.py data），不要手動修改。',
             '// 用途：campaign_migrate.html 的遷移來源，以及報表讀不到 Firestore 時的備援。',
             'window.CAMP_DATA={']
    for k, n in enumerate(ARRAYS):
        lines.append('"%s":[' % n)
        arr = data[n]
        for j, r in enumerate(arr):
            lines.append(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + (',' if j < len(arr) - 1 else ''))
        lines.append(']' + (',' if k < len(ARRAYS) - 1 else ''))
    lines.append('};')
    with open(DATA_JS, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('campaign_data.js：' + '、'.join('%s %d 筆' % (n, len(data[n])) for n in ARRAYS))
    return data


LOADER = r'''<style>
#camp-src{position:fixed;left:10px;bottom:10px;z-index:9999;font-size:11px;padding:4px 10px;border-radius:8px;background:rgba(15,23,42,.78);color:#e2e8f0;pointer-events:none}
#camp-src.bad{background:#dc2626;color:#fff}
#camp-loading{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(245,247,250,.85);z-index:9998;font-size:14px;color:#475569}
.camp-import-link{margin-left:auto;font-size:12px;font-weight:600;color:#e5e7eb;text-decoration:none;border:1px solid #374151;border-radius:8px;padding:6px 12px}
.camp-import-link:hover{background:#1f2937}
@media print{#camp-src,.camp-import-link{display:none}}
</style>
<div id="camp-loading">資料載入中…</div>
<script>
// ── 資料載入器：從 Firestore 讀 camp_months，讀不到就用 campaign_data.js 備援 ──
window.__campReady=(async()=>{
  try{
    const FB='https://www.gstatic.com/firebasejs/10.12.2/';
    const [{initializeApp},{getFirestore,collection,getDocs},{firebaseConfig}]=await Promise.all([
      import(FB+'firebase-app.js'),import(FB+'firebase-firestore.js'),import('./firebase-config.js')
    ]);
    const db=getFirestore(initializeApp(firebaseConfig));
    const snap=await getDocs(collection(db,'camp_months'));
    const out={RAW:[],PROD:[],YQ:[]};
    snap.docs.forEach(d=>{const x=d.data();if(out[x.kind])out[x.kind].push(...(x.records||[]));});
    if(!out.RAW.length)throw new Error('Firestore 沒有資料');
    for(const k in out){out[k].sort((a,b)=>(a._o||0)-(b._o||0));out[k].forEach(r=>{delete r._o;});}
    return {RAW:out.RAW,YQ_RAW:out.YQ,PROD_RAW:out.PROD,source:'Firestore',ok:true};
  }catch(e){
    console.error('[活動成效] Firestore 讀取失敗，改用備援檔',e);
    await new Promise((res,rej)=>{const s=document.createElement('script');s.src='campaign_data.js?v='+Date.now();s.onload=res;s.onerror=rej;document.head.appendChild(s);});
    const d=window.CAMP_DATA;
    return {RAW:d.RAW,YQ_RAW:d.YQ_RAW,PROD_RAW:d.PROD_RAW,source:'campaign_data.js（備援）',ok:false,err:String(e&&e.message||e)};
  }
})();
window.__campReady.then(d=>{
  window.__CAMP=d;
  const s=document.createElement('script');
  s.textContent=document.getElementById('camp-main').textContent;
  document.body.appendChild(s);
  const ld=document.getElementById('camp-loading');if(ld)ld.remove();
  const b=document.createElement('div');b.id='camp-src';
  b.textContent='資料來源：'+d.source+'｜原渥 '+d.RAW.length+'・產品 '+d.PROD_RAW.length+'・原綺 '+d.YQ_RAW.length+' 筆';
  if(!d.ok){b.className='bad';b.textContent='⚠️ 雲端資料讀取失敗，顯示的是備份資料，可能不是最新｜'+b.textContent;}
  document.body.appendChild(b);
}).catch(e=>{
  const ld=document.getElementById('camp-loading');
  if(ld)ld.innerHTML='<span style="color:#dc2626">資料載入失敗：'+String(e&&e.message||e)+'</span>';
});
</script>
'''

HSUB = '<p id="hsub">載入中…</p>\n    </div>'
LINK = '<a class="camp-import-link" href="campaign_import.html">資料匯入</a>'


def to_cloud(src):
    if MAIN_MARK in src:
        sys.exit('已經是 Firestore 版了。')
    # 由後往前換，位置才不會跑掉
    spans = sorted(((n,) + find_array(src, n)[:2] for n in ARRAYS), key=lambda x: -x[1])
    for n, a, b in spans:
        src = src[:a] + 'const %s=window.__CAMP.%s;' % (n, n) + src[b:]
    raw_at = src.index('const RAW=window.__CAMP.RAW;')
    tag = src.rfind('<script>', 0, raw_at)
    if tag < 0 or src[tag:raw_at].strip() != '<script>':
        raise ValueError('主程式的 <script> 不在 RAW 正前方，請人工檢查')
    src = src[:tag] + LOADER + MAIN_MARK + src[tag + len('<script>'):]
    if src.count(HSUB) != 1:
        raise ValueError('找不到標題列 hsub，無法加「資料匯入」連結')
    src = src.replace(HSUB, HSUB + '\n    ' + LINK)
    return src


def cmd_test():
    out = to_cloud(read_src())
    out = out.replace('<title>原渥集團｜活動成效統計</title>', '<title>【測試版】原渥集團｜活動成效統計</title>')
    with open(TEST_HTML, 'w', encoding='utf-8') as f:
        f.write(out)
    print('已產生 campaign_test.html')


def cmd_official():
    cmd_data()
    out = to_cloud(read_src())
    with open(SRC, 'w', encoding='utf-8') as f:
        f.write(out)
    imp = os.path.join(ROOT, 'campaign_import.html')
    with open(imp, encoding='utf-8') as f:
        s = f.read()
    s = s.replace("const REPORT_URL='campaign_test.html';", "const REPORT_URL='lalueur_campaign.html';")
    s = s.replace('<a href="campaign_test.html" id="reportLink">', '<a href="lalueur_campaign.html" id="reportLink">')
    with open(imp, 'w', encoding='utf-8') as f:
        f.write(s)
    print('lalueur_campaign.html 已切換成讀 Firestore；campaign_import.html 的報表連結已改回正式版')


if __name__ == '__main__':
    {'data': cmd_data, 'test': cmd_test, 'official': cmd_official}.get(
        sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
