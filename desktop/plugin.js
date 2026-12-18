// hermes-xkit Desktop 半边：侧栏入口 + 配置页（与 dsh-xkit 0.3.2 设置栏目逐项对齐）。
// 无 JSX（jsx() 写法），只 import @hermes/plugin-sdk + react。
// 数据走后端 /api/plugins/hermes-xkit/*（ctx.rest）；代理密码永不回显，
// 未改动时保存/测试发 __unchanged__ 哨兵。配置存 plugins.entries settings，
// 与 config_schema 自动表单同一落点，保存即生效。
import * as sdk from '@hermes/plugin-sdk';
import React from 'react';
import { jsx, jsxs } from 'react/jsx-runtime';

const {
  SIDEBAR_NAV_AREA, ROUTES_AREA, PALETTE_AREA,
} = sdk;

const S = {
  root: { display: 'flex', flexDirection: 'column', gap: 14, padding: '4px 2px 20px', fontSize: 13, lineHeight: 1.55, color: 'var(--ui-text, inherit)', overflowY: 'auto', height: '100%', boxSizing: 'border-box' },
  chips: { display: 'flex', flexWrap: 'wrap', gap: 6 },
  chip: { padding: '3px 10px', borderRadius: 999, border: '1px solid var(--ui-border, #ddd)', fontSize: 12, color: 'var(--ui-text-muted, #666)' },
  card: { border: '1px solid var(--ui-border, #e5e5e5)', borderRadius: 12, padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 10, background: 'var(--ui-surface, transparent)' },
  title: { fontWeight: 600, fontSize: 13 },
  hint: { fontSize: 12, color: 'var(--ui-text-muted, #888)' },
  row: { display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  input: { flex: '1 1 220px', height: 30, padding: '0 9px', borderRadius: 8, border: '1px solid var(--ui-border, #ddd)', background: 'var(--ui-bg, transparent)', color: 'inherit', fontSize: 13 },
  num: { width: 90, flex: 'none', height: 30, padding: '0 9px', borderRadius: 8, border: '1px solid var(--ui-border, #ddd)', background: 'var(--ui-bg, transparent)', color: 'inherit', fontSize: 13 },
  btn: { height: 30, padding: '0 12px', borderRadius: 8, border: '1px solid var(--ui-border, #ddd)', background: 'var(--ui-surface, transparent)', color: 'inherit', cursor: 'pointer', fontSize: 13 },
  btnPrimary: { height: 30, padding: '0 14px', borderRadius: 8, border: '1px solid var(--ui-accent, #111)', background: 'var(--ui-accent, #111)', color: 'var(--ui-bg, #fff)', cursor: 'pointer', fontSize: 13, fontWeight: 600 },
  seg: (on) => ({ height: 28, padding: '0 12px', borderRadius: 999, cursor: 'pointer', fontSize: 12, border: '1px solid var(--ui-border, #ddd)', background: on ? 'var(--ui-accent, #111)' : 'transparent', color: on ? 'var(--ui-bg, #fff)' : 'inherit' }),
  bar: { height: 6, borderRadius: 999, background: 'var(--ui-surface-muted, #eee)', overflow: 'hidden' },
  msg: (ok) => ({ fontSize: 12, color: ok ? 'var(--ui-success, #15803d)' : 'var(--ui-danger, #b91c1c)' }),
};

function makePage(ctx) {
  const rest = async (path, body) => {
    if (!ctx || typeof ctx.rest !== 'function') {
      throw new Error('后端未启用：请先在 Capabilities → Plugins 启用 hermes-xkit（Python 半边）后重试');
    }
    try {
      return body === undefined
        ? await ctx.rest(path)
        : await ctx.rest(path, { method: 'POST', body });
    } catch (e) {
      const text = (e && e.message) || String(e);
      throw new Error(text + '（若后端未开，请先启用 hermes-xkit 插件）');
    }
  };

  function SettingsPage() {
    const [data, setData] = React.useState(null);
    const [form, setForm] = React.useState(null);
    const [proxyEdited, setProxyEdited] = React.useState(false);
    const [busy, setBusy] = React.useState('');
    const [msg, setMsg] = React.useState(null);
    const [confirmCleanup, setConfirmCleanup] = React.useState(false);

    const applyData = (d) => {
      setData(d);
      setForm({
        proxyUrl: d.settings.proxyUrlMasked || '',
        downloadRegion: d.settings.downloadRegion,
        searchDirect: d.settings.searchDirect,
        allowMediaDownload: d.settings.allowMediaDownload,
        mediaDir: d.settings.mediaDir,
        mediaMaxFiles: d.settings.mediaMaxFiles,
        mediaMaxMB: d.settings.mediaMaxMB,
      });
      setProxyEdited(false);
    };
    React.useEffect(() => {
      rest('/status').then(applyData)
        .catch((e) => setMsg({ ok: false, text: '读取设置失败：' + e.message }));
      let off = null;
      try {
        off = ctx.onEvent && ctx.onEvent('plugin.hermes-xkit.settings.changed', () => {
          rest('/status').then(applyData).catch(() => {});
        });
      } catch (e) { /* 旧宿主无事件，忽略 */ }
      return () => { try { off && off(); } catch (e) {} };
    }, []);

    if (!data || !form) {
      return jsxs('div', { style: S.root, children: [
        jsx('div', { style: { fontWeight: 600, fontSize: 15 }, children: '𝕏 hermes-xkit' }),
        jsx('div', { style: S.hint, children: '免登录读 X 帖子 · 评论 · 账号 · 搜索' }),
        msg
          ? jsx('div', { style: S.msg(false), children: msg.text })
          : jsx('div', { style: S.hint, children: '加载中…' }),
      ] });
    }
    const rt = data.runtime, media = data.media;
    const set = (k, v) => setForm((f) => Object.assign({}, f, { [k]: v }));
    const regionLabel = rt.country ? (rt.country + ' · ' + rt.region) : rt.region;
    const usedMB = Math.round(media.usedBytes / 1024 / 1024 * 10) / 10;
    const pct = Math.min(100, Math.max(
      media.maxFiles ? media.usedFiles / media.maxFiles * 100 : 0,
      media.maxMB ? usedMB / media.maxMB * 100 : 0));

    const save = async () => {
      setBusy('save'); setMsg(null);
      try {
        const d = await rest('/save', {
          proxyUrl: proxyEdited ? form.proxyUrl : '__unchanged__',
          downloadRegion: form.downloadRegion,
          searchDirect: form.searchDirect,
          allowMediaDownload: form.allowMediaDownload,
          mediaDir: form.mediaDir,
          mediaMaxFiles: Number(form.mediaMaxFiles),
          mediaMaxMB: Number(form.mediaMaxMB),
        });
        applyData(d);
        setMsg({ ok: true, text: '已保存，立即生效（不用重启）。' });
      } catch (e) { setMsg({ ok: false, text: '保存失败：' + e.message }); }
      setBusy('');
    };
    const reset = async () => {
      setBusy('reset');
      try { applyData(await rest('/reset', {})); setMsg({ ok: true, text: '已恢复默认。' }); }
      catch (e) { setMsg({ ok: false, text: e.message }); }
      setBusy('');
    };
    const testProxy = async () => {
      setBusy('test'); setMsg(null);
      try {
        const r = await rest('/test-proxy', { proxyUrl: proxyEdited ? form.proxyUrl : '__unchanged__' });
        setMsg(r.ok
          ? { ok: true, text: '✓ 连接正常 · 出口在 ' + r.country + ' · 延迟 ' + r.latencyMs + 'ms' + (r.viaProxy ? '（经代理）' : '（直连）') }
          : { ok: false, text: '连接失败：' + r.error });
      } catch (e) { setMsg({ ok: false, text: '测试失败：' + e.message }); }
      setBusy('');
    };
    const pickFolder = async () => {
      setBusy('pick');
      try {
        if (ctx.files && typeof ctx.files.requestFolder === 'function') {
          const r = await ctx.files.requestFolder();
          if (r && r.ok && r.folder && r.folder.path) set('mediaDir', r.folder.path);
          else if (r && !r.ok) setMsg({ ok: false, text: '无法打开目录选择，请手动填写路径' });
        } else {
          setMsg({ ok: false, text: '宿主没有目录选择服务，请手动填写路径' });
        }
      } catch (e) { setMsg({ ok: false, text: '无法打开目录选择，请手动填写路径' }); }
      setBusy('');
    };
    const cleanup = async () => {
      setBusy('cleanup'); setConfirmCleanup(false);
      try {
        const d = await rest('/cleanup', { confirm: true });
        applyData(d);
        setMsg({ ok: true, text: '已清理 ' + d.cleanup.removed + ' 个插件下载的文件。' });
      } catch (e) { setMsg({ ok: false, text: e.message }); }
      setBusy('');
    };

    return jsxs('div', { style: S.root, children: [
      jsxs('div', { children: [
        jsx('div', { style: { fontWeight: 600, fontSize: 15 }, children: '𝕏 hermes-xkit' }),
        jsx('div', { style: S.hint, children: '免登录读 X 帖子 · 评论 · 账号 · 搜索' }),
      ] }),
      jsxs('div', { style: S.chips, children: [
        jsx('span', { style: S.chip, children: 'Python ' + rt.pythonVersion }),
        jsx('span', { style: S.chip, children: rt.curlAvailable ? 'curl 可用' : 'curl 未找到' }),
        jsx('span', { style: S.chip, children: '出口 ' + regionLabel }),
        jsx('span', { style: S.chip, children: '下载源 ' + (rt.downloadSource || '—') }),
      ] }),
      rt.lastError ? jsx('div', { style: S.msg(false), children: '上次运行时错误：' + rt.lastError }) : null,

      jsxs('div', { style: S.card, children: [
        jsx('div', { style: S.title, children: '出网代理' }),
        jsxs('div', { style: S.row, children: [
          jsx('input', {
            style: S.input, value: form.proxyUrl, spellCheck: false,
            placeholder: 'socks5://127.0.0.1:7890（留空直连）',
            onChange: (e) => { set('proxyUrl', e.target.value); setProxyEdited(true); },
          }),
          jsx('button', { style: S.btn, disabled: busy === 'test', onClick: testProxy, children: busy === 'test' ? '测试中…' : '测试连接' }),
        ] }),
        jsxs('div', { style: S.row, children: [
          jsx('span', { style: S.hint, children: '常用预设（只填入输入框，不自动保存/测试，填后可改）：' }),
          jsx('button', { style: S.btn, onClick: () => { set('proxyUrl', 'socks5://127.0.0.1:7890'); setProxyEdited(true); }, children: 'Clash 默认端口' }),
          jsx('button', { style: S.btn, onClick: () => { set('proxyUrl', 'socks5://127.0.0.1:10808'); setProxyEdited(true); }, children: 'v2rayN 默认端口' }),
        ] }),
        jsx('div', { style: S.hint, children: '支持 http / https / socks5。账号密码只存本机，界面脱敏显示。国内直连时搜索通道容易超时，配代理可明显改善。' }),
      ] }),

      jsxs('div', { style: S.card, children: [
        jsx('div', { style: S.title, children: '下载地区（装 uv / Python 时选源）' }),
        jsx('div', { style: S.row, children: [['auto', '自动判断'], ['cn', '国内镜像'], ['global', '国外官方']].map(([v, label]) =>
          jsx('button', { style: S.seg(form.downloadRegion === v), onClick: () => set('downloadRegion', v), children: label }, v)) }),
        jsxs('div', { style: S.row, children: [
          jsxs('label', { style: { display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }, children: [
            jsx('input', { type: 'checkbox', checked: form.searchDirect === 'allow', onChange: (e) => set('searchDirect', e.target.checked ? 'allow' : 'forbid') }),
            '允许直连搜索',
          ] }),
          jsx('span', { style: S.hint, children: '关掉后无 Tor/代理时不直连搜索服务，不暴露本机出口 IP' }),
        ] }),
      ] }),

      jsxs('div', { style: S.card, children: [
        jsx('div', { style: S.title, children: '媒体下载' }),
        jsxs('label', { style: { display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }, children: [
          jsx('input', { type: 'checkbox', checked: form.allowMediaDownload, onChange: (e) => set('allowMediaDownload', e.target.checked) }),
          '允许下载图片 / 视频',
        ] }),
        jsx('div', { style: S.hint, children: '模型只能下载到下面这个文件夹，不能自己选路径，也不能改这里的设置。' }),
        jsx('div', { style: S.hint, children: '存放位置' + (data.settings.mediaDirIsDefault ? '（默认）' : '') }),
        jsxs('div', { style: S.row, children: [
          jsx('input', { style: S.input, value: form.mediaDir, spellCheck: false, onChange: (e) => set('mediaDir', e.target.value) }),
          jsx('button', { style: S.btn, disabled: busy === 'pick', onClick: pickFolder, children: '选择文件夹…' }),
        ] }),
        jsx('div', { style: S.hint, children: '已用 ' + usedMB + ' MB · ' + media.usedFiles + ' 个文件（上限 ' + media.maxMB + ' MB · ' + media.maxFiles + ' 个文件，哪个先到哪个生效）' }),
        jsx('div', { style: S.bar, children: jsx('div', { style: { height: '100%', width: pct + '%', background: pct >= 100 ? 'var(--ui-danger, #b91c1c)' : 'var(--ui-accent, #2563eb)' } }) }),
        jsxs('div', { style: S.row, children: [
          jsx('span', { style: S.hint, children: '最多文件数' }),
          jsx('input', { style: S.num, type: 'number', min: 1, max: 500, value: form.mediaMaxFiles, onChange: (e) => set('mediaMaxFiles', e.target.value) }),
          jsx('span', { style: S.hint, children: '最多占用 MB' }),
          jsx('input', { style: S.num, type: 'number', min: 10, max: 5120, value: form.mediaMaxMB, onChange: (e) => set('mediaMaxMB', e.target.value) }),
        ] }),
        jsxs('div', { style: S.row, children: [
          jsx('button', { style: S.btn, onClick: () => rest('/open-folder', {}).catch((e) => setMsg({ ok: false, text: e.message })), children: '在文件管理器中打开' }),
          confirmCleanup
            ? jsxs('span', { style: S.row, children: [
                jsx('span', { style: S.hint, children: '只删插件下载的文件，你自己的文件不动。确认？' }),
                jsx('button', { style: S.btn, disabled: busy === 'cleanup', onClick: cleanup, children: '确认清理' }),
                jsx('button', { style: S.btn, onClick: () => setConfirmCleanup(false), children: '取消' }),
              ] })
            : jsx('button', { style: S.btn, onClick: () => setConfirmCleanup(true), children: '清理已下载' }),
        ] }),
        jsx('div', { style: S.hint, children: '换位置后旧文件不自动搬走；上限调小到比已用还少时不删文件，只暂停新下载。' }),
      ] }),

      msg ? jsx('div', { style: S.msg(msg.ok), children: msg.text }) : null,
      jsxs('div', { style: S.row, children: [
        jsx('button', { style: S.btn, disabled: busy === 'reset', onClick: reset, children: '恢复默认' }),
        jsx('button', { style: S.btnPrimary, disabled: busy === 'save', onClick: save, children: busy === 'save' ? '保存中…' : '保存设置' }),
      ] }),
    ] });
  }
  return SettingsPage;
}

export default {
  id: 'hermes-xkit',
  name: '𝕏 hermes-xkit',
  register(ctx) {
    const Page = makePage(ctx);
    const render = () => jsx(Page, {});
    try {
      ctx.register({
        id: 'hermes-xkit-nav', area: SIDEBAR_NAV_AREA, order: 16,
        data: { path: '/hermes-xkit', label: '𝕏 hermes-xkit', codicon: 'mention' },
      });
    } catch (e) { /* 旧宿主无侧栏面，设置页兜底 */ }
    try {
      ctx.register({
        id: 'hermes-xkit-page', area: ROUTES_AREA, title: '𝕏 hermes-xkit',
        data: { path: '/hermes-xkit' }, render,
      });
    } catch (e) { /* 同上 */ }
    try {
      if (typeof ctx.registerSettingsPage === 'function') {
        ctx.registerSettingsPage({
          id: 'hermes-xkit', title: '𝕏 hermes-xkit', icon: 'mention', order: 16, render,
        });
      }
    } catch (e) { /* config_schema 自动表单兜底 */ }
    try {
      if (PALETTE_AREA) {
        ctx.register({
          id: 'hermes-xkit-open', area: PALETTE_AREA,
          data: {
            id: 'hermes-xkit.open', label: '打开 hermes-xkit',
            keywords: ['xkit', 'twitter', 'x'],
            run: () => { try { sdk.host && sdk.host.navigate('/hermes-xkit'); } catch (e) {} },
          },
        });
      }
    } catch (e) { /* palette 可选 */ }
  },
};
