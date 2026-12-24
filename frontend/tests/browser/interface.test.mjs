/**
 * Testes de navegador. Só para desenvolvimento: precisam de Node, do pacote
 * playwright-core e de um Chromium. A interface não depende de nada disto.
 *
 *   PLAYWRIGHT=/caminho/playwright-core/index.mjs CHROMIUM_PATH=/caminho/chromium \
 *   node --test tests/browser/interface.test.mjs
 */
import { test, before, after, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PACKAGE_FILES } from '../../config/package-files.js';
import { PACKAGE_NAME } from '../../services/package.js';
import { readZip } from '../zip.mjs';
import { staticServer, contractServer } from './servers.mjs';

const { chromium } = await import(process.env.PLAYWRIGHT ?? 'playwright-core');

const ROUTES = [
  'dashboard',
  ...['', '/comparar', '/historico', '/cobertura'].map((t) => `mercados${t}`),
  ...['', '/analises', '/hipoteses', '/decisoes', '/modelos'].map((t) => `ai-core${t}`),
  ...['', '/comparar', '/experimentos', '/nova'].map((t) => `estrategias${t}`),
  ...['', '/historico'].map((t) => `backtesting${t}`),
  ...['', '/consultas', '/indexacao'].map((t) => `conhecimento${t}`),
  ...['', '/versoes', '/promocao', '/registro', '/modelos'].map((t) => `evolucao${t}`),
  ...['', '/posicoes', '/auditoria', '/calculadora'].map((t) => `risco${t}`),
  ...['', '/eventos', '/recursos', '/contratos', '/diagnostico'].map((t) => `sistema${t}`),
  ...['', '/dados', '/integracoes', '/modulos', '/geral', '/sobre'].map((t) => `configuracoes${t}`),
];
const AREAS = [
  'dashboard',
  'mercados',
  'ai-core',
  'estrategias',
  'backtesting',
  'conhecimento',
  'evolucao',
  'risco',
  'sistema',
  'configuracoes',
];

let browser;
let site;
/** Tudo o que um teste abre é fechado aqui, mesmo quando ele falha. */
const cleanup = [];
before(async () => {
  site = await staticServer();
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
    headless: true,
    args: ['--no-sandbox'],
  });
});
after(async () => {
  await browser?.close();
  site?.server.closeAllConnections();
  site?.server.close();
});

afterEach(async () => {
  for (const close of cleanup.splice(0)) await close();
});

async function startContract(override) {
  const api = await contractServer(override);
  cleanup.push(() => {
    api.server.closeAllConnections();
    api.server.close();
  });
  return api;
}

async function open({ width = 1440, height = 900, prefs, ...context } = {}) {
  const touch = width < 800;
  const ctx = await browser.newContext({
    viewport: { width, height },
    hasTouch: touch,
    isMobile: touch,
    acceptDownloads: true,
    ...context,
  });
  if (prefs)
    await ctx.addInitScript((p) => {
      if (location.protocol.startsWith('http') && !localStorage.getItem('investai.prefs.v1'))
        localStorage.setItem('investai.prefs.v1', p);
    }, JSON.stringify(prefs));
  cleanup.push(() => ctx.close().catch(() => {}));
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(`erro: ${e.message}`));
  page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`));
  const go = async (route) => {
    await page.goto('about:blank');
    await page.goto(`${site.url}/#/${route}`);
    await settle();
  };
  const settle = async () => {
    await page.waitForFunction(
      () => document.querySelector('.page[data-page]') && !document.querySelector('.page .skel'),
      null,
      { timeout: 20000 },
    );
    await page.waitForTimeout(120);
  };
  return { ctx, page, errors, go, settle, close: () => ctx.close() };
}

for (const width of [360, 393, 768, 1024, 1440, 1920])
  test(`${width}px: todas as rotas abrem, sem erro, sem rolagem lateral, com procedência e gráficos`, async () => {
    const s = await open({ width });
    const problems = [];
    for (const route of ROUTES) {
      await s.go(route);
      const r = await s.page.evaluate(() => {
        const all = [...document.querySelectorAll('.page .cell')];
        return {
          h1: document.querySelector('.page h1')?.textContent,
          over: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          untagged: all
            .filter((c) => {
              const t = c.querySelector('[data-prov]');
              return (
                t &&
                !t.textContent.trim() &&
                !c.querySelector('[data-state], .none') &&
                c.querySelector('.cell-b')?.textContent.trim()
              );
            })
            .map((c) => c.getAttribute('aria-label')),
          blank: [...document.querySelectorAll('.page canvas')].filter((c) => c.dataset.drawn !== '1').length,
          junk: /undefined|NaN|\[object|null\b/.exec(document.querySelector('.page').innerText)?.[0],
        };
      });
      if (!r.h1) problems.push(`${route}: sem título`);
      if (r.over > 0) problems.push(`${route}: passa ${r.over}px da tela`);
      if (r.untagged.length) problems.push(`${route}: sem procedência em ${r.untagged}`);
      if (r.blank) problems.push(`${route}: ${r.blank} gráfico sem desenho`);
      if (r.junk) problems.push(`${route}: texto "${r.junk}"`);
    }
    assert.deepEqual([...problems, ...s.errors], []);
    await s.close();
  });

test('menu lateral, barra inferior e folha "Mais" levam às dez áreas', async () => {
  const wide = await open();
  await wide.go('dashboard');
  for (const id of AREAS) {
    await wide.page.click(`.side [data-nav="${id}"]`);
    await wide.page.waitForSelector(`.page[data-page="${id}"]`);
    assert.equal(await wide.page.getAttribute(`.side [data-nav="${id}"]`, 'aria-current'), 'page');
  }
  await wide.page.goBack();
  await wide.page.waitForSelector('.page[data-page="sistema"]');
  await wide.close();
  const phone = await open({ width: 393, height: 852 });
  await phone.go('dashboard');
  for (const id of AREAS) {
    if (await phone.page.isVisible(`.bar [data-nav="${id}"]`)) await phone.page.tap(`.bar [data-nav="${id}"]`);
    else {
      await phone.page.tap('.bar [data-more]');
      await phone.page.tap(`.sheet [data-nav="${id}"]`);
    }
    await phone.page.waitForSelector(`.page[data-page="${id}"]`);
  }
  assert.deepEqual([...wide.errors, ...phone.errors], []);
  await phone.close();
});

test('todo botão, seletor e opção de cada rota produz efeito', async () => {
  const s = await open({ permissions: ['clipboard-read', 'clipboard-write'] });
  let downloads = 0;
  s.page.on('download', () => {
    downloads += 1;
  });
  const dead = [];
  let count = 0;
  const SEL =
    '.page button:not([disabled]), .page select:not([disabled]), .page input[type=radio]:not([disabled]), .page input[type=checkbox]:not([disabled]), .page [data-row], .page summary';
  for (const route of ROUTES) {
    await s.go(route);
    const total = await s.page.locator(SEL).count();
    // Listas longas repetem o mesmo controle: testa os 45 primeiros e o último.
    const picks = [...new Set([...Array(Math.min(total, 45)).keys(), total - 1])].filter((i) => i >= 0);
    for (const i of picks) {
      if (i > 0) {
        await s.page.evaluate(() => {
          for (const k of Object.keys(localStorage)) localStorage.removeItem(k);
        });
        await s.go(route);
      }
      const el = s.page.locator(SEL).nth(i);
      if (!(await el.count()) || !(await el.isVisible())) continue;
      const info = await el.evaluate((e) => ({
        tag: e.tagName,
        type: e.type,
        text: (e.innerText || e.getAttribute('aria-label') || e.name || '').trim().slice(0, 40),
        on: e.getAttribute('aria-pressed') === 'true' || e.checked === true,
      }));
      const before = downloads;
      await s.page.evaluate(() => {
        window.__m = 0;
        window.__o?.disconnect();
        window.__o = new MutationObserver((l) => {
          window.__m += l.filter(
            (x) => !(x.target.closest?.('[data-clock]') || x.target.parentElement?.closest('[data-clock]')),
          ).length;
        });
        window.__o.observe(document.documentElement, {
          subtree: true,
          childList: true,
          attributes: true,
          characterData: true,
        });
        window.__h = location.hash;
        window.__v = () =>
          [...document.querySelectorAll('input, select, textarea')].map((e) => e.value + e.checked).join('|');
        window.__f = window.__v();
        window.__p = JSON.stringify(localStorage);
      });
      if (info.tag === 'SELECT') {
        const values = await el.evaluate((e) =>
          [...e.options].filter((o) => !o.disabled && !o.selected).map((o) => o.value),
        );
        if (!values.length) continue;
        await el.selectOption(values[0]);
      } else if (info.type === 'radio' || info.type === 'checkbox') {
        if (info.on && info.type === 'radio') continue;
        await el.dispatchEvent('click');
      } else await el.click({ timeout: 4000 });
      count += 1;
      await s.page.waitForTimeout(150);
      const effect = await s.page.evaluate(
        () =>
          window.__m > 0 ||
          location.hash !== window.__h ||
          JSON.stringify(localStorage) !== window.__p ||
          window.__v() !== window.__f ||
          !!document.querySelector('dialog[open]'),
      );
      if (!effect && downloads === before && !info.on) dead.push(`${route}: ${info.tag} "${info.text}"`);
    }
  }
  console.log(`controles acionados: ${count}; arquivos exportados: ${downloads}`);
  // Trocar para o modo API ou testar a conexão sem backend gera recusa de rede, como esperado.
  const unexpected = s.errors.filter((e) => !e.includes('ERR_CONNECTION_REFUSED'));
  assert.deepEqual([...dead, ...unexpected], []);
  await s.close();
});

test('todo link interno leva a uma rota que existe', async () => {
  const s = await open();
  const links = new Set();
  for (const route of ROUTES) {
    await s.go(route);
    for (const h of await s.page.$$eval('a[href^="#/"]', (l) => l.map((a) => a.getAttribute('href'))))
      links.add(h.slice(2));
  }
  const known = new Set(ROUTES);
  assert.deepEqual(
    [...links].filter((l) => !known.has(l.split('?')[0])),
    [],
  );
  for (const l of [...links].filter((x) => x.includes('?')).slice(0, 60)) await s.go(l);
  assert.deepEqual(s.errors, []);
  await s.close();
});

test('os cinco estados forçados aparecem em todas as áreas', async () => {
  const s = await open({ width: 393, height: 852 });
  await s.go('configuracoes/dados');
  for (const status of ['loading', 'empty', 'error', 'disconnected', 'not_implemented']) {
    await s.page.locator(`[name="forced"][value="${status}"]`).dispatchEvent('click');
    await s.page.waitForSelector('.strip.forced');
    for (const id of AREAS.filter((a) => a !== 'configuracoes')) {
      await s.page.evaluate((h) => {
        location.hash = `#/${h}`;
      }, id);
      await s.page.waitForSelector(
        `.page[data-page="${id}"] ${status === 'loading' ? '.skel' : `[data-state="${status}"]`}`,
        { timeout: 6000 },
      );
      assert.equal(
        await s.page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
        false,
        `${status} ${id}`,
      );
    }
    await s.page.evaluate(() => {
      location.hash = '#/configuracoes/dados';
    });
    await s.page.waitForSelector('.page[data-page="configuracoes"] [name="forced"]');
  }
  await s.page.click('[data-unforce]');
  await s.page.waitForSelector('.strip.demo');
  assert.deepEqual(s.errors, []);
  await s.close();
});

test('contraste do texto nos três temas', async () => {
  const low = [];
  for (const theme of ['abissal', 'grafite', 'claro']) {
    const s = await open({ prefs: { theme } });
    for (const route of [
      ...AREAS,
      'backtesting/historico',
      'evolucao/promocao',
      'risco/auditoria',
      'sistema/diagnostico',
      'configuracoes/dados',
    ]) {
      await s.go(route);
      low.push(
        ...(await s.page.evaluate(
          ([t, r]) => {
            const probe = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
            const rgba = (c) => {
              probe.clearRect(0, 0, 1, 1);
              probe.fillStyle = c;
              probe.fillRect(0, 0, 1, 1);
              const d = probe.getImageData(0, 0, 1, 1).data;
              return [d[0], d[1], d[2], d[3] / 255];
            };
            const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3]));
            const lum = (c) => {
              const [x, y, z] = c.map((v) => {
                const n = v / 255;
                return n <= 0.03928 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
              });
              return 0.2126 * x + 0.7152 * y + 0.0722 * z;
            };
            const out = new Map();
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const el = walker.currentNode.parentElement;
              if (
                !walker.currentNode.data.trim() ||
                !el.checkVisibility?.({ opacityProperty: true, visibilityProperty: true }) ||
                el.closest('.sr, .skip, [disabled], option')
              )
                continue;
              const chain = [];
              for (let e = el; e; e = e.parentElement) {
                const b = rgba(getComputedStyle(e).backgroundColor);
                if (b[3] > 0) chain.push(b);
                if (b[3] === 1) break;
              }
              const bg = chain.reverse().reduce((acc, b) => over(b, acc), [0, 0, 0]);
              const st = getComputedStyle(el);
              const fg = over(rgba(st.color), bg);
              const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
              const ratio = (a + 0.05) / (b + 0.05);
              const big = parseFloat(st.fontSize) >= 24 || (parseFloat(st.fontSize) >= 18.6 && +st.fontWeight >= 700);
              if (ratio < (big ? 3 : 4.5))
                out.set(
                  `${el.tagName}.${el.className}`,
                  `${t} ${r} ${ratio.toFixed(2)} ${el.tagName}.${el.className} "${walker.currentNode.data.trim().slice(0, 24)}"`,
                );
            }
            return [...out.values()];
          },
          [theme, route],
        )),
      );
    }
    assert.deepEqual(s.errors, []);
    await s.close();
  }
  assert.deepEqual(low, []);
});

test('áreas de toque no celular têm pelo menos 36px de altura', async () => {
  const s = await open({ width: 393, height: 852 });
  const small = new Set();
  for (const route of ROUTES) {
    await s.go(route);
    for (const x of await s.page.$$eval(
      '.page button, .page .btn, .tabs a, .bar a, .bar button, .page select, .page input:not([type=radio]):not([type=checkbox])',
      (l, r) =>
        l
          .filter((e) => e.checkVisibility() && !e.matches('.link, .btn-t') && e.getBoundingClientRect().height < 36)
          .map(
            (e) =>
              `${r}: ${e.className} ${Math.round(e.getBoundingClientRect().height)}px "${(e.innerText || e.name).slice(0, 20)}"`,
          ),
      route,
    ))
      small.add(x);
  }
  assert.deepEqual([...small], []);
  await s.close();
});

test('preferências persistem; área escondida some do menu e da rota', async () => {
  const s = await open();
  await s.go('configuracoes');
  await s.page.locator('[data-pref="theme"][value="claro"]').dispatchEvent('click');
  await s.go('configuracoes/modulos');
  await s.page.locator('[data-mod][value="conhecimento"]').dispatchEvent('click');
  await s.go('conhecimento');
  assert.equal(await s.page.getAttribute('html', 'data-theme'), 'claro');
  assert.equal(await s.page.getAttribute('.page', 'data-page'), 'dashboard');
  assert.equal(await s.page.locator('.side [data-nav="conhecimento"]').count(), 0);
  const saved = await s.page.evaluate(() => Object.keys(localStorage).sort());
  assert.ok(
    saved.every((k) => k.startsWith('investai.')),
    saved.join(),
  );
  assert.deepEqual(s.errors, []);
  await s.close();
});

test('teclado: Ctrl+K abre a busca, Enter navega, Esc fecha', async () => {
  const s = await open();
  await s.go('dashboard');
  await s.page.keyboard.press('Control+k');
  await s.page.waitForSelector('dialog.pal[open]');
  await s.page.keyboard.type('auditoria');
  await s.page.waitForTimeout(400);
  await s.page.keyboard.press('Enter');
  await s.page.waitForSelector('.page[data-page="risco"]');
  assert.match(s.page.url(), /risco\/auditoria/);
  await s.page.keyboard.press('Control+k');
  await s.page.keyboard.press('Escape');
  assert.equal(await s.page.locator('dialog[open]').count(), 0);
  assert.deepEqual(s.errors, []);
  await s.close();
});

test('fluxo: criar variação, validar, salvar rascunho, testar no Backtesting, exportar e excluir', async () => {
  const s = await open();
  await s.go('estrategias/nova?base=donchian');
  await s.page.click('.page button[type="submit"]');
  assert.match(await s.page.innerText('[data-err]'), /nome com pelo menos 3 letras/);
  await s.page.fill('[name="name"]', 'Donchian <b>teste</b>');
  const param = s.page.locator('[data-params] input').first();
  const max = Number(await param.getAttribute('max'));
  await param.fill(String(max + 1));
  await s.page.click('.page button[type="submit"]');
  assert.notEqual(await s.page.innerText('[data-err]'), '');
  await param.fill(String(max));
  await s.page.click('.page button[type="submit"]');
  await s.page.waitForURL(/estrategias\?id=rascunho-/);
  await s.settle();
  assert.match(await s.page.innerText('[data-slot="sheet"]'), /Donchian <b>teste<\/b>/);
  await s.page.click('text=Testar no Backtesting');
  await s.page.waitForSelector('.page[data-page="backtesting"]');
  await s.settle();
  assert.match(await s.page.innerText('.page'), /Rascunho: Donchian/);
  assert.match(await s.page.innerText('.page'), /Profit Factor/);
  const saved = await s.page.evaluate(() => JSON.parse(localStorage.getItem('investai.local.execucoes')));
  assert.equal(Object.values(saved[0].req.params).includes(max), true, 'o parâmetro do rascunho chegou ao motor');
  const file = s.page.waitForEvent('download');
  await s.page.click('text=Relatório');
  assert.match((await file).suggestedFilename(), /\.md$/);
  await s.go('estrategias');
  await s.page.locator('[data-slot="list"] a', { hasText: 'Donchian <b>' }).click();
  await s.page.click('[data-act="del"]');
  await s.page.locator('dialog[open] .btn.danger').click();
  await s.page.waitForTimeout(300);
  assert.equal(await s.page.locator('[data-slot="list"] a', { hasText: 'Donchian <b>' }).count(), 0);
  assert.deepEqual(s.errors, []);
});

test('fluxo: custos maiores pioram o backtest; calculadora valida o stop; IA recusa ordem', async () => {
  const s = await open();
  await s.go('backtesting');
  const result = () =>
    s.page.evaluate(() => JSON.parse(localStorage.getItem('investai.local.execucoes'))[0].summary.ret);
  const base = await result();
  await s.page.fill('[name="fee"]', '0.5');
  await s.page.click('.page button[type="submit"]');
  await s.page.waitForFunction((n) => JSON.parse(localStorage.getItem('investai.local.execucoes')).length > n, 1);
  assert.ok((await result()) < base, 'taxa de 0,5% deveria reduzir o retorno');
  await s.go('risco/calculadora');
  await s.page.fill('[name="entry"]', '60000');
  await s.page.fill('[name="stop"]', '61000');
  await s.page.keyboard.press('Enter');
  await s.page.waitForTimeout(400);
  assert.match(await s.page.innerText('.page'), /abaixo da entrada/i);
  await s.go('ai-core');
  await s.page.fill('#ask', 'compre btc agora');
  await s.page.keyboard.press('Enter');
  await s.page.waitForTimeout(900);
  assert.match(await s.page.innerText('.page'), /não (pode|posso|executa|tem autoridade)|fora d/i);
  assert.deepEqual(s.errors, []);
});

test('cenários mudam o Risk Gate em todas as telas', async () => {
  const s = await open();
  for (const [id, text] of [
    ['limite-diario', /Limite de perda diária atingido/],
    ['exposicao-maxima', /Exposição máxima atingida/],
  ]) {
    await s.go('configuracoes/dados');
    await s.page.locator(`[data-pref="demoScenario"][value="${id}"]`).dispatchEvent('click');
    for (const route of ['dashboard', 'risco']) {
      await s.go(route);
      assert.match(await s.page.innerText('.page'), text, `${id} em ${route}`);
      assert.match(await s.page.innerText('[data-gatepill]'), /bloqueado/);
    }
  }
  assert.equal(await s.page.locator('button', { hasText: /liberar|ignorar|desbloquear|for[cç]ar/i }).count(), 0);
  assert.deepEqual(s.errors, []);
});

test('download do aplicativo: no celular, pelo menu Mais, o zip traz todos os arquivos intactos', async () => {
  const s = await open({ width: 393, height: 852 });
  await s.go('dashboard');
  await s.page.tap('.bar [data-more]');
  await s.page.locator('.sheet a', { hasText: 'Baixar o aplicativo' }).tap();
  await s.page.waitForSelector('[data-act="zip"]');
  const wait = s.page.waitForEvent('download');
  await s.page.tap('[data-act="zip"]');
  const file = await wait;
  assert.equal(file.suggestedFilename(), PACKAGE_NAME);
  const got = readZip(readFileSync(await file.path()));
  assert.equal(got.size, PACKAGE_FILES.length);
  for (const f of PACKAGE_FILES)
    assert.ok(got.get(`frontend/${f}`).equals(readFileSync(new URL(`../../${f}`, import.meta.url))), f);
  assert.match(await s.page.innerText('[data-zip]'), /pasta de downloads/);
  await s.page.route('**/README.md', (r) => r.abort());
  await s.page.tap('[data-act="zip"]');
  await s.page.waitForSelector('[data-zip].t-neg');
  assert.match(await s.page.innerText('[data-zip]'), /parou de responder/);
  assert.equal(await s.page.isEnabled('[data-act="zip"]'), true);
});

test('modo API sem backend: mostra desconexão e nenhum dado demonstrativo', async () => {
  const s = await open({ prefs: { dataMode: 'api', apiBase: 'http://127.0.0.1:9' } });
  for (const id of AREAS.filter((a) => a !== 'configuracoes')) {
    await s.go(id);
    await s.page.waitForSelector('[data-state="disconnected"]');
    assert.equal(await s.page.locator('.page .prov:text-is("DEMO")').count(), 0, id);
  }
  assert.match(await s.page.innerText('[data-strip]'), /Desconectado/);
  assert.deepEqual(
    s.errors.filter((e) => e.startsWith('erro')),
    [],
  );
  await s.close();
});

test('modo API com servidor de contrato: todas as rotas funcionam', async () => {
  const api = await startContract();
  const s = await open({ prefs: { dataMode: 'api', apiBase: api.url } });
  for (const route of ROUTES) {
    await s.go(route);
    assert.equal(
      await s.page.locator('.page [data-state="error"], .page [data-state="disconnected"]').count(),
      0,
      route,
    );
  }
  assert.match(await s.page.innerText('[data-strip]'), /Backend local conectado/);
  assert.ok(api.seen.every((r) => r.cookie === undefined));
  assert.deepEqual(
    [...new Set(api.seen.filter((r) => r.method === 'POST').map((r) => r.path))].filter(
      (p) => !/\/(risk\/evaluate|backtests|ai\/messages)$/.test(p),
    ),
    [],
  );
  console.log(`pedidos feitos ao servidor de contrato: ${api.seen.length}`);
  assert.deepEqual(
    s.errors.filter((e) => e.startsWith('erro')),
    [],
  );
  await s.close();
});

test('modo API com respostas ruins: erro 500, contrato quebrado, sem procedência e execução ligada', async () => {
  const json =
    (body, status = 200) =>
    (res) =>
      res.writeHead(status, { 'Content-Type': 'application/json' }).end(JSON.stringify(body));
  const api = await startContract({
    'account.equity': json({ error: { message: 'Banco ocupado.' } }, 500),
    'account.summary': json({ data: { equity: 'mil' } }),
    health: json({ meta: {}, data: { app: 'INVEST AI', version: '0.1.0', mode: 'LIVE', execution: 'ENABLED' } }),
    'decisions.list': json({
      data: [
        {
          id: 1,
          asset: '<img src=x onerror="window.__xss=1">',
          action: 'COMPRA',
          created_at: '2026-01-02 03:04:05',
          reason: {},
        },
      ],
    }),
  });
  const s = await open({ prefs: { dataMode: 'api', apiBase: api.url } });
  await s.go('dashboard');
  const text = await s.page.innerText('.page');
  assert.match(text, /Os dados recebidos não seguem o contrato|Banco ocupado/);
  await s.page.waitForSelector('.strip.error');
  assert.match(await s.page.innerText('[data-strip]'), /não confirmou que a execução real está desativada/);
  await s.go('ai-core/decisoes');
  assert.match(await s.page.innerText('.page'), /ORIGEM NÃO INFORMADA/i);
  assert.equal(await s.page.evaluate(() => window.__xss), undefined);
  assert.deepEqual(
    s.errors.filter((e) => e.startsWith('erro')),
    [],
  );
  await s.close();
});
