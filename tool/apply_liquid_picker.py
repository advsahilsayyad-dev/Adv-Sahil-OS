"""Apply a bounded, auditable RC1 browser upgrade to the extracted build source."""
from pathlib import Path
import argparse
import subprocess

PICKER = r"""(() => {
  'use strict';
  const hosts = new Set(['services.ecourts.gov.in', 'filing.ecourts.gov.in',
    'efiling.ecourts.gov.in', 'eqjcourts.gov.in', 'bhulekh.mahabhumi.gov.in']);
  if (window.top !== window || location.protocol !== 'https:' ||
      !hosts.has(location.hostname) || window.__advocateGlassPickerV1) return;
  window.__advocateGlassPickerV1 = true;
  const nativeOnly = new WeakSet();
  let current = null;
  const element = (tag, text, className) => {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (className) e.className = className;
    return e;
  };
  const disabled = option => option.disabled ||
    (option.parentElement?.tagName === 'OPTGROUP' && option.parentElement.disabled);
  function open(select) {
    if (current) return current.select === select;
    if (!document.documentElement || !select.isConnected) return false;
    const host = element('div');
    const root = host.attachShadow({mode:'closed'});
    host.style.cssText = 'all:initial;position:fixed;inset:0;z-index:2147483647;display:block;';
    const css = element('style');
    css.textContent = ':host{color-scheme:light dark}*{box-sizing:border-box}' +
      '.veil{position:absolute;inset:0;background:rgba(14,25,45,.48);backdrop-filter:blur(9px);display:grid;place-items:center;padding:16px;font:16px system-ui,sans-serif}' +
      '.panel{width:min(480px,100%);max-height:85vh;max-height:85dvh;display:flex;flex-direction:column;gap:12px;padding:20px;border:1px solid rgba(255,255,255,.75);border-radius:28px;background:linear-gradient(145deg,rgba(255,255,255,.97),rgba(222,233,246,.96));color:#142943;box-shadow:0 24px 90px rgba(0,0,0,.35);animation:appear .18s ease-out}' +
      '@keyframes appear{from{opacity:0;transform:scale(.96) translateY(8px)}to{opacity:1;transform:none}}' +
      '@media(prefers-reduced-motion:reduce){.panel{animation:none}}' +
      '@media(prefers-color-scheme:dark){.panel{background:linear-gradient(145deg,#263e58,#15263d);color:#f2f5fa;border-color:#657b93}.list{background:#1a2f46!important}.row:hover{background:#324c67!important}input{background:#192f47!important;color:#fff!important}}' +
      'h2,p{margin:0}h2{font-size:21px;overflow-wrap:anywhere}p{font-size:13px;opacity:.85}input{width:100%;padding:12px 14px;border:1px solid #8b9eaf;border-radius:18px;background:#fff;color:#142943;font:inherit;min-height:44px}' +
      '.list{overflow:auto;overscroll-behavior:contain;min-height:80px;background:rgba(255,255,255,.56);border-radius:17px;padding:4px;flex:1}' +
      'button{font:inherit;color:inherit;cursor:pointer;border:0;background:transparent;border-radius:14px;min-height:44px;padding:9px 12px;text-align:left}button:focus-visible,input:focus-visible{outline:3px solid #b78b42;outline-offset:2px}' +
      '.row{width:100%;display:flex;justify-content:space-between;align-items:center;gap:12px;overflow-wrap:anywhere}.row:hover{background:#dce7f4}.row:disabled{opacity:.45;cursor:not-allowed}.tick{color:#a4772d;font-weight:700;flex-shrink:0}.actions{display:flex;flex-wrap:wrap;gap:5px;justify-content:flex-end}.primary{background:#d8b474;color:#13263e;font-weight:650}.secondary{font-size:14px}.empty{padding:15px}';
    root.append(css);
    const veil = element('div',undefined,'veil');
    const panel = element('div',undefined,'panel');
    panel.setAttribute('role','dialog');
    panel.setAttribute('aria-modal','true');
    const label = select.labels?.[0]?.textContent?.trim() || select.getAttribute('aria-label') || 'Select an option';
    panel.setAttribute('aria-label',label);
    panel.append(element('h2',label),element('p',select.multiple?'Choose options, then tap Done.':'Choose an option from the list.'));
    const search = element('input');
    search.type='search'; search.placeholder='Search / शोधा / खोजें';
    search.setAttribute('aria-label','Search options');
    panel.append(search);
    const list = element('div',undefined,'list');
    list.setAttribute('role','group'); list.setAttribute('aria-label','Options');
    panel.append(list);
    const options = Array.from(select.options);
    let selected = new Set(options.map((o,i)=>o.selected?i:-1).filter(i=>i>=0));
    const close = (focus=true) => {
      if (current?.host !== host) return;
      host.remove(); current=null;
      if (focus && select.isConnected) select.focus({preventScroll:true});
    };
    const unchanged = () => select.isConnected && !select.disabled &&
      options.length === select.options.length &&
      options.every((option,i)=>option === select.options[i]);
    const commit = () => {
      if (!unchanged()) { close(false); return; }
      const before = options.map(o=>o.selected);
      if (select.multiple) options.forEach((o,i)=>{
        if (!disabled(o)) o.selected=selected.has(i);
      });
      else {
        const i=Array.from(selected)[0];
        if (i===undefined || disabled(options[i])) { close(); return; }
        select.selectedIndex=i;
      }
      const changed=options.some((o,i)=>o.selected!==before[i]);
      close();
      if(changed) {
        select.dispatchEvent(new Event('input',{bubbles:true}));
        select.dispatchEvent(new Event('change',{bubbles:true}));
      }
    };
    function render() {
      list.replaceChildren();
      const query=search.value.normalize('NFKC').toLocaleLowerCase().trim();
      options.forEach((o,i)=>{
        const group=o.parentElement?.tagName==='OPTGROUP'?o.parentElement.label:'';
        const title=(group?group+' · ':'')+(o.label||o.textContent||o.value);
        if (!title.normalize('NFKC').toLocaleLowerCase().includes(query)) return;
        const button=element('button',undefined,'row'); button.type='button';
        button.disabled=disabled(o);
        button.setAttribute('aria-pressed',String(selected.has(i)));
        button.append(element('span',title),element('span',selected.has(i)?'✓':'','tick'));
        button.addEventListener('click',()=>{
          if(!unchanged()){close(false);return;}
          if(select.multiple){if(selected.has(i))selected.delete(i);else selected.add(i);render();const rows=Array.from(list.querySelectorAll('button'));const next=rows.find(row=>row.firstChild?.textContent===title);next?.focus();}
          else {selected=new Set([i]);commit();}
        });
        list.append(button);
      });
      if(!list.childElementCount)list.append(element('p','No matching options','empty'));
    }
    search.addEventListener('input',render);
    const actions=element('div',undefined,'actions');
    const action=(label,fn,primary=false)=>{
      const btn=element('button',label,primary?'primary':'secondary');
      btn.type='button'; btn.addEventListener('click',fn); actions.append(btn);
    };
    action('Use native picker',()=>{nativeOnly.add(select);close();});
    action('Cancel',()=>close());
    if(select.multiple)action('Done',commit,true);
    panel.append(actions);veil.append(panel);root.append(veil);
    veil.addEventListener('click',e=>{if(e.target===veil)close();});
    root.addEventListener('keydown',e=>{
      if(e.key==='Escape'){e.preventDefault();close();}
      if(e.key==='Tab'){
        const focusable=Array.from(panel.querySelectorAll('button:not(:disabled),input'));
        const first=focusable[0],last=focusable[focusable.length-1];
        if(e.shiftKey && root.activeElement===first){e.preventDefault();last?.focus();}
        else if(!e.shiftKey && root.activeElement===last){e.preventDefault();first?.focus();}
      }
      e.stopPropagation();
    });
    for(const type of ['click','pointerdown','mousedown','input','change','keyup'])
      root.addEventListener(type,e=>e.stopPropagation());
    render();
    document.documentElement.append(host);
    current={host,select};
    // Don't force the mobile keyboard open; users can tap Search when needed.
    panel.tabIndex=-1;panel.focus({preventScroll:true});
    return true;
  }
  function intercept(event) {
    const select=event.target instanceof Element?event.target.closest('select'):null;
    if(!select || select.disabled || select.matches(':disabled') ||
       nativeOnly.has(select) || select.size>1 || !select.options.length) return;
    if(event.type==='keydown' && !['Enter',' ','ArrowDown'].includes(event.key))return;
    if(event.button!==undefined && event.button!==0)return;
    try {
      if(open(select)){event.preventDefault();event.stopImmediatePropagation();}
    }catch(_){if(current){current.host.remove();current=null;}}
  }
  for(const type of ['pointerdown','mousedown','click','keydown'])
    document.addEventListener(type,intercept,true);
})();"""

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit("Unexpected RC1 source anchor: " + old[:80])
    return text.replace(old, new, 1)

def apply(root):
    portal = root / "lib" / "portals.dart"
    text = portal.read_text(encoding="utf-8")
    text = replace_once(text, "import 'documents.dart';", "import 'documents.dart';\nimport 'legal_picker.dart';")
    text = replace_once(text, "    'e-QJCourts · Revenue courts': 'https://eqjcourts.gov.in/',",
                        "    'e-QJCourts · Revenue courts': 'https://eqjcourts.gov.in/',\n    'Mahabhulekh · 7/12': 'https://bhulekh.mahabhumi.gov.in/',")
    text = replace_once(text, "          onLoadStop: (_, url) {", "          onLoadStop: (controller, url) async {")
    old = """              tab.progress = 1;
            });
            if (tab == current && !addressFocus.hasFocus)
              address.text = tab.url;
          },"""
    new = """              tab.progress = 1;
            });
            if (tab == current && !addressFocus.hasFocus)
              address.text = tab.url;
            if (isLegalPickerHost(url?.toString())) {
              try {
                await controller.evaluateJavascript(source: legalPickerScript);
              } catch (_) {
                // Keep the original website controls if enhancement is unsupported.
              }
            }
          },"""
    text = replace_once(text, old, new)
    portal.write_text(text, encoding="utf-8")
    dart = """// Local UI enhancement only: no scraping, credentials or privileged bridge.
bool isLegalPickerHost(String? value) {
  final uri = Uri.tryParse(value ?? '');
  return uri != null && uri.scheme == 'https' && const {
    'services.ecourts.gov.in',
    'filing.ecourts.gov.in',
    'efiling.ecourts.gov.in',
    'eqjcourts.gov.in',
    'bhulekh.mahabhumi.gov.in',
  }.contains(uri.host);
}

const legalPickerScript = r'''""" + PICKER + "''';\n"
    (root / "lib" / "legal_picker.dart").write_text(dart, encoding="utf-8")
    (root / "test" / "legal_picker_test.dart").write_text("""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/legal_picker.dart';

void main() {
  test('enhancement only on exact HTTPS court hosts', () {
    expect(isLegalPickerHost('https://filing.ecourts.gov.in/form'), isTrue);
    expect(isLegalPickerHost('https://efiling.ecourts.gov.in/'), isTrue);
    expect(isLegalPickerHost('https://bhulekh.mahabhumi.gov.in/'), isTrue);
    expect(isLegalPickerHost('http://filing.ecourts.gov.in/'), isFalse);
    expect(isLegalPickerHost('https://filing.ecourts.gov.in.evil.test/'), isFalse);
    expect(isLegalPickerHost('https://evil.test/?filing.ecourts.gov.in'), isFalse);
    expect(isLegalPickerHost(null), isFalse);
  });
}
""", encoding="utf-8")
    (root / "tool" / "legal_picker.js").write_text(PICKER, encoding="utf-8")
    subprocess.run(["node", "--check", str(root / "tool" / "legal_picker.js")], check=True)
    print("Applied RC1 legal picker and host allowlist test.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    apply(parser.parse_args().source)
