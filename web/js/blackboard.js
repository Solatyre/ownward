import { api } from './api.js';
import { h, append, clear, chip, announce, formatMs, pageHead, disclosure, setDisclosureOpen } from './dom.js';

const DEFAULT_INSTITUTIONS = [
  {
    id: 'sheffield',
    name: 'University of Sheffield',
    vle_name: 'Blackboard Learn Ultra',
    base_url: 'https://vle.shef.ac.uk',
    city: 'Sheffield',
    courses_prefix: 'COM/EEE/LAW',
  },
  {
    id: 'manchester',
    name: 'University of Manchester',
    vle_name: 'Blackboard Learn',
    base_url: 'https://online.manchester.ac.uk',
    city: 'Manchester',
    courses_prefix: 'COMP/EEEN/LAWS',
  },
  {
    id: 'leeds',
    name: 'University of Leeds',
    vle_name: 'Minerva (Blackboard Ultra)',
    base_url: 'https://minerva.leeds.ac.uk',
    city: 'Leeds',
    courses_prefix: 'COMP/ELEC/LAW',
  },
  {
    id: 'imperial',
    name: 'Imperial College London',
    vle_name: 'Blackboard Learn',
    base_url: 'https://bb.imperial.ac.uk',
    city: 'London',
    courses_prefix: 'COMP/ELEC/BUSI',
  },
  {
    id: 'bristol',
    name: 'University of Bristol',
    vle_name: 'Blackboard Learn',
    base_url: 'https://www.ole.bris.ac.uk',
    city: 'Bristol',
    courses_prefix: 'COMS/EENG/LAWD',
  },
  {
    id: 'custom',
    name: 'Other / Custom Institution (Enter VLE URL)',
    vle_name: 'Custom Blackboard Learn',
    base_url: '',
    city: '',
    courses_prefix: '',
  },
];

function extractDomain(url) {
  if (!url) return '';
  try {
    return new URL(url).hostname;
  } catch {
    return String(url).replace(/^https?:\/\//i, '').replace(/\/.*$/, '');
  }
}

export function createBlackboardView(root, ctx) {
  const state = {
    status: null,
    institutions: DEFAULT_INSTITUTIONS,
    institution: 'sheffield',
    source: 'sandbox',
    baseUrl: 'https://vle.shef.ac.uk',
    bearerToken: '',
    courses: [],
    selectedCourseId: '',
    uploadFilename: '',
    uploadRawContent: '',
    uploadBase64: '',
    extracted: null,
    traces: [],
    busy: false,
    syncing: false,
    errorMsg: '',
    infoMsg: '',
    copiedConfig: false,
  };

  function getActiveInstitution() {
    return (
      state.institutions.find((inst) => inst.id === state.institution) ||
      DEFAULT_INSTITUTIONS[0]
    );
  }

  function getSources() {
    const inst = getActiveInstitution();
    const mirrorTitle =
      inst.id === 'custom'
        ? 'Offline UK University Mirror'
        : `${inst.name} Mirror`;
    const mirrorSubtitle =
      inst.id === 'custom'
        ? 'Select a UK university above to browse 4 built-in courses'
        : `4 tailored ${inst.courses_prefix || 'UK'} modules (${inst.vle_name})`;
    return [
      {
        id: 'sandbox',
        title: mirrorTitle,
        subtitle: mirrorSubtitle,
      },
      {
        id: 'upload',
        title: 'Upload Blackboard Export',
        subtitle: 'Local .html, .md, .py, .txt, .zip, or .imscc package',
      },
      {
        id: 'live_rest',
        title: 'Live Blackboard Learn REST API',
        subtitle: 'Official HTTPS /learn/api/public/v1 connector (token scrubbed)',
      },
    ];
  }

  function appendTraces(newTraces) {
    if (!Array.isArray(newTraces)) return;
    state.traces = [...newTraces, ...state.traces].slice(0, 30);
  }

  async function loadStatusAndCourses() {
    state.busy = true;
    state.errorMsg = '';
    render();
    try {
      const status = await api.mcpStatus();
      state.status = status;
      if (Array.isArray(status.institutions) && status.institutions.length > 0) {
        state.institutions = status.institutions;
      } else if (status.institutions && typeof status.institutions === 'object') {
        const list = Object.values(status.institutions);
        if (list.length > 0) state.institutions = list;
      }
      const activeInst = getActiveInstitution();
      if (!state.baseUrl && activeInst.base_url) {
        state.baseUrl = activeInst.base_url;
      }
      appendTraces(status.rpc_trace || status.trace || []);
      ctx.emit('mcp-status', status);
    } catch (err) {
      state.errorMsg = `MCP status check failed: ${err.message}`;
    }

    if (state.source === 'sandbox') {
      await fetchCourses();
    } else {
      state.busy = false;
      render();
    }
  }

  async function fetchCourses() {
    state.busy = true;
    state.errorMsg = '';
    state.infoMsg = '';
    render();
    try {
      const payload = {
        source: state.source,
        institution: state.institution,
        base_url: state.source === 'live_rest' ? state.baseUrl.trim() : '',
        bearer_token: state.source === 'live_rest' ? state.bearerToken.trim() : '',
      };
      const res = await api.listBlackboardCourses(payload);
      state.courses = res.courses || (res.result && res.result.courses) || [];
      appendTraces(res.trace || res.rpc_trace || res.traces || []);
      if (state.courses.length > 0) {
        const hasSelected = state.courses.some(
          (c) => (c.course_id || c.id) === state.selectedCourseId
        );
        if (!hasSelected) {
          state.selectedCourseId = state.courses[0].course_id || state.courses[0].id;
        }
      } else {
        state.selectedCourseId = '';
      }
      const inst = getActiveInstitution();
      announce(`Loaded ${state.courses.length} ${inst.name} Blackboard courses via MCP.`);
    } catch (err) {
      state.errorMsg = `Failed to list courses: ${err.message}`;
    } finally {
      state.busy = false;
      render();
    }
  }

  async function handleInstitutionChange(newInstitutionId) {
    state.institution = newInstitutionId;
    const inst = getActiveInstitution();
    state.extracted = null;
    state.selectedCourseId = '';
    state.errorMsg = '';
    state.infoMsg = '';

    if (inst.id === 'custom') {
      state.baseUrl = '';
      state.source = 'live_rest';
      state.courses = [];
      render();
      announce('Switched to Live Blackboard Learn REST API mode. Enter your custom institution HTTPS VLE URL.');
      requestAnimationFrame(() => {
        const urlInput = document.getElementById('bb-rest-url');
        if (urlInput) urlInput.focus();
      });
      return;
    }

    state.baseUrl = inst.base_url || '';

    if (state.source === 'sandbox') {
      await fetchCourses();
    } else {
      render();
      const domain = extractDomain(inst.base_url);
      announce(
        state.source === 'live_rest'
          ? `Selected ${inst.name}. Auto-filled Blackboard REST URL ${inst.base_url}.`
          : `Selected ${inst.name}${domain ? ` (${domain})` : ''}.`
      );
    }
  }

  async function extractCourse(courseId = null) {
    state.busy = true;
    state.errorMsg = '';
    state.infoMsg = '';
    if (courseId) state.selectedCourseId = courseId;
    render();
    try {
      const payload = {
        source: state.source,
        institution: state.institution,
        course_id: state.source === 'upload' ? '' : state.selectedCourseId,
        raw_content: state.source === 'upload' ? state.uploadRawContent : '',
        filename: state.source === 'upload' ? state.uploadFilename || 'export.md' : '',
        content_base64: state.source === 'upload' ? state.uploadBase64 : '',
        base_url: state.source === 'live_rest' ? state.baseUrl.trim() : '',
        bearer_token: state.source === 'live_rest' ? state.bearerToken.trim() : '',
      };
      const res = await api.extractBlackboardPack(payload);
      state.extracted = res.pack || res.assignment || res.extracted || res;
      if (res.guardrails && !state.extracted.guardrails) {
        state.extracted.guardrails = res.guardrails;
      }
      appendTraces(res.trace || res.rpc_trace || res.traces || []);
      const blocked = Number(
        (state.extracted.guardrails && state.extracted.guardrails.blocked) || 0
      );
      announce(
        blocked > 0
          ? `Extracted assignment pack. Guardrail quarantined ${blocked} prompt injection attempt.`
          : 'Extracted clean Blackboard Viva pack.'
      );
    } catch (err) {
      state.errorMsg = `Extraction failed: ${err.message}`;
    } finally {
      state.busy = false;
      render();
    }
  }

  async function syncAndStartViva() {
    if (!state.extracted) return;
    state.syncing = true;
    state.errorMsg = '';
    render();
    try {
      const pack = state.extracted.assignment || state.extracted;
      const res = await api.syncBlackboardPack({
        source: state.source,
        institution: state.institution,
        course_id: state.source === 'upload' ? '' : state.selectedCourseId,
        raw_content: state.source === 'upload' ? state.uploadRawContent : '',
        filename: state.source === 'upload' ? state.uploadFilename : '',
        content_base64: state.source === 'upload' ? state.uploadBase64 : '',
        base_url: state.source === 'live_rest' ? state.baseUrl.trim() : '',
        bearer_token: state.source === 'live_rest' ? state.bearerToken.trim() : '',
      });
      appendTraces(res.trace || res.rpc_trace || res.traces || []);
      const syncedId =
        (res.assignment && res.assignment.id) || res.assignment_id || res.id || pack.id;
      state.infoMsg = `Synced "${pack.title || syncedId}" into Ownword SQLite store.`;
      announce('Synced Blackboard assignment into Ownword. Opening Live Viva.');
      ctx.emit('assignment-synced', { assignmentId: syncedId });
      ctx.navigateTo('viva', { assignmentId: syncedId });
    } catch (err) {
      state.errorMsg = `Sync failed: ${err.message}`;
    } finally {
      state.syncing = false;
      render();
    }
  }

  function handleExportUpload(ev) {
    const file = ev.target.files && ev.target.files[0];
    if (!file) return;
    if (file.size > 256 * 1024) {
      state.errorMsg = 'Export file exceeds 256 KB security limit.';
      render();
      return;
    }
    state.uploadFilename = file.name;
    state.errorMsg = '';
    const isBinary = /\.(zip|imscc)$/i.test(file.name);
    const reader = new FileReader();
    reader.onload = () => {
      if (isBinary) {
        const bytes = new Uint8Array(reader.result);
        let binary = '';
        for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
        state.uploadBase64 = btoa(binary);
        state.uploadRawContent = '';
      } else {
        state.uploadRawContent = String(reader.result || '');
        state.uploadBase64 = '';
      }
      state.infoMsg = `Loaded Blackboard export "${file.name}" (${file.size} bytes). Click Extract & Sanitize below.`;
      render();
    };
    if (isBinary) {
      reader.readAsArrayBuffer(file);
    } else {
      reader.readAsText(file);
    }
  }

  function getMcpConfigText() {
    if (state.status && state.status.mcp_config) {
      return JSON.stringify(state.status.mcp_config, null, 2);
    }
    return JSON.stringify(
      {
        mcpServers: {
          'vivaprep-blackboard-mcp': {
            command: 'python',
            args: ['-m', 'mcp.blackboard_mcp'],
            transport: 'stdio',
          },
        },
      },
      null,
      2
    );
  }

  async function copyMcpConfig() {
    try {
      await navigator.clipboard.writeText(getMcpConfigText());
      state.copiedConfig = true;
      render();
      announce('Copied mcp.json to clipboard');
      setTimeout(() => {
        state.copiedConfig = false;
        render();
      }, 2200);
    } catch {
      state.errorMsg = 'Clipboard permission unavailable — please copy from the code block manually.';
      render();
    }
  }

  // Auto-reveal only when something new appears, so manual open/closed state survives refreshes.
  let lastShownPack = null;
  let lastShownError = '';
  let lastTraceErrors = 0;

  function render() {
    clear(root);
    const traceErrors = state.traces.filter((t) => t.status === 'error').length;

    const activeInst = getActiveInstitution();
    const activeDomain = extractDomain(activeInst.base_url);
    const headerPillText =
      activeInst.id === 'custom'
        ? `${activeInst.vle_name} · Enter HTTPS VLE URL`
        : `${activeInst.name} · ${activeInst.vle_name}${activeDomain ? ` · ${activeDomain}` : ''}`;

    const rawServer = state.status && state.status.server;
    const serverName =
      typeof rawServer === 'string'
        ? rawServer
        : (rawServer && rawServer.name) || (state.status && state.status.name) || 'vivaprep-blackboard-mcp';
    const protoVer = (state.status && (state.status.protocol_version || state.status.protocol)) || '2024-11-05';
    const protocol = protoVer.includes('JSON-RPC') ? protoVer : `JSON-RPC 2.0 (${protoVer})`;
    const toolsCount =
      (state.status && (state.status.tool_count ?? (Array.isArray(state.status.tools) ? state.status.tools.length : 4))) || 4;

    const pack = state.extracted ? state.extracted.assignment || state.extracted : null;
    const guardrails = (state.extracted && state.extracted.guardrails) || (pack && pack.guardrails) || null;
    const blockedCount = Number((guardrails && guardrails.blocked) || 0);
    const passedCount = Number((guardrails && guardrails.passed) || 0);
    const guardDetails = (guardrails && guardrails.details) || [];
    const blockedDetails = guardDetails.filter(
      (d) => typeof d === 'string' || d.blocked === true || d.status === 'blocked'
    );

    const topBanner = h(
      'div',
      { class: 'card card--elevated stack' },
      h(
        'div',
        { class: 'card-header' },
        h(
          'div',
          null,
          h('h3', { class: 'card-title' }, 'Blackboard Learn MCP Sync Studio'),
          h(
            'p',
            { class: 'card-subtitle' },
            'Standard JSON-RPC 2.0 MCP Server ingesting course rubrics, lecture notes, and student submissions with Python prompt-injection quarantine'
          )
        ),
        h(
          'div',
          { class: 'row' },
          chip(`${serverName}`, 'indigo'),
          chip(`${protocol}`, 'sky'),
          chip(`${toolsCount} MCP Tools`, 'emerald')
        )
      ),

      // Prominent UK University / Institution Picker (works across all 3 modes)
      h(
        'div',
        { class: 'institution-bar' },
        h(
          'div',
          { class: 'field institution-field' },
          h('label', { class: 'field-label', for: 'bb-institution-select' }, 'University / Institution'),
          h(
            'select',
            {
              id: 'bb-institution-select',
              class: 'select',
              value: state.institution,
              disabled: state.busy || state.syncing,
              onChange: (e) => handleInstitutionChange(e.target.value),
            },
            state.institutions.map((inst) =>
              h('option', { value: inst.id }, inst.name)
            )
          )
        ),
        h(
          'div',
          { class: 'institution-meta', id: 'bb-institution-badge' },
          chip(headerPillText, activeInst.id === 'custom' ? 'amber' : 'indigo'),
          activeInst.city ? chip(activeInst.city, 'sky') : null
        )
      ),

      disclosure(
        'bb-mcp-config',
        'MCP client configuration',
        h(
          'div',
          { class: 'stack', style: { gap: '8px' } },
          h(
            'div',
            { class: 'row row--between' },
            h('span', { class: 'muted', style: { fontSize: '0.8rem' } }, 'mcp.json for Claude Desktop / Cursor / Antigravity. Runs over stdio with zero login-wall scraping.'),
            h(
              'button',
              { type: 'button', class: 'btn btn--sm btn--primary', onClick: copyMcpConfig },
              state.copiedConfig ? '✓ Copied mcp.json' : 'Copy mcp.json'
            )
          ),
          h('pre', { class: 'code-block' }, getMcpConfigText())
        ),
        { id: 'bb-mcp-config-disclosure' }
      )
    );

    // 3-Mode Source Switcher (lives in the source disclosure, not the setup one)
    const sourceSwitcher = h(
        'div',
        { class: 'source-switcher', role: 'group', 'aria-label': 'Blackboard ingestion source' },
        getSources().map((src) =>
          h(
            'button',
            {
              type: 'button',
              class: 'btn source-btn',
              'aria-pressed': state.source === src.id ? 'true' : 'false',
              onClick: () => {
                setDisclosureOpen('bb-source', true);
                state.source = src.id;
                state.errorMsg = '';
                state.infoMsg = '';
                if (src.id === 'sandbox') {
                  if (state.institution === 'custom') {
                    state.institution = 'sheffield';
                    const defInst = getActiveInstitution();
                    state.baseUrl = defInst.base_url || 'https://vle.shef.ac.uk';
                  }
                  fetchCourses();
                } else {
                  if (src.id === 'live_rest' && activeInst.id !== 'custom') {
                    state.baseUrl = activeInst.base_url || state.baseUrl;
                  }
                  render();
                }
              },
            },
            h(
              'div',
              null,
              h('div', { style: { fontWeight: '750' } }, src.title),
              h('div', { class: 'muted', style: { fontSize: '0.74rem', whiteSpace: 'normal' } }, src.subtitle)
            )
          )
        )
    );

    // Source Controls Area
    let sourceBody;
    if (state.source === 'sandbox') {
      sourceBody = h(
        'div',
        { class: 'card stack' },
        h(
          'div',
          { class: 'card-header' },
          h(
            'div',
            null,
            h('h3', { class: 'card-title' }, `${activeInst.name} · ${activeInst.vle_name} Mirror`),
            h('p', { class: 'card-subtitle' }, 'Select any module card to invoke blackboard_extract_viva_pack via JSON-RPC 2.0')
          ),
          h(
            'div',
            { class: 'row' },
            activeDomain ? chip(activeDomain, 'sky') : null,
            h(
              'button',
              { type: 'button', class: 'btn btn--sm', disabled: state.busy, onClick: fetchCourses },
              state.busy ? 'Loading…' : 'Refresh Courses'
            )
          )
        ),
        state.courses.length > 0
          ? h(
              'div',
              { class: 'course-grid' },
              state.courses.map((c) => {
                const cid = c.course_id || c.id;
                const selected = cid === state.selectedCourseId;
                return h(
                  'div',
                  { class: `course-card ${selected ? 'course-card--selected' : ''}` },
                  h(
                    'div',
                    { class: 'row row--between' },
                    chip(c.code || cid, 'indigo'),
                    chip(c.assignment_type === 'essay' ? 'Essay Defense' : 'Code Defense', 'sky')
                  ),
                  h('div', { style: { fontWeight: '750', fontSize: '0.92rem' } }, c.assignment_title || c.title),
                  h(
                    'div',
                    { class: 'muted', style: { fontSize: '0.78rem' } },
                    `${c.title || ''}${c.department ? ` · ${c.department}` : ''} · ${c.instructor || activeInst.name}`
                  ),
                  h(
                    'div',
                    { class: 'row row--between', style: { marginTop: 'auto', paddingTop: '6px' } },
                    h('span', { class: 'muted', style: { fontSize: '0.75rem' } }, `${c.item_count || 4} items`),
                    h(
                      'button',
                      {
                        type: 'button',
                        class: 'btn btn--sm btn--primary',
                        disabled: state.busy,
                        onClick: () => extractCourse(cid),
                      },
                      'Extract & Sanitize'
                    )
                  )
                );
              })
            )
          : h('div', { class: 'empty-state' }, state.busy ? 'Querying Blackboard MCP courses…' : 'No courses loaded yet.')
      );
    } else if (state.source === 'upload') {
      sourceBody = h(
        'div',
        { class: 'card stack' },
        h(
          'div',
          { class: 'card-header' },
          h(
            'div',
            null,
            h('h3', { class: 'card-title' }, 'Local Blackboard Course Export Parser'),
            h('p', { class: 'card-subtitle' }, 'Upload .html, .htm, .md, .txt, .py, .zip, or .imscc (<= 256 KB) or paste course content below')
          ),
          h(
            'label',
            { class: 'btn btn--primary', for: 'bb-export-file' },
            'Choose Export File',
            h('input', {
              id: 'bb-export-file',
              type: 'file',
              accept: '.html,.htm,.md,.txt,.py,.zip,.imscc',
              class: 'sr-only',
              onChange: handleExportUpload,
            })
          )
        ),
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: 'bb-export-paste' }, 'Or Paste Blackboard Assignment HTML / Markdown / Code'),
          h('textarea', {
            id: 'bb-export-paste',
            class: 'textarea textarea--code',
            value: state.uploadRawContent,
            placeholder: '# COM1099 Lab Rubric\n- Complexity (50%)\n\n```python\ndef solve(x):\n    return x * 2\n```',
            onInput: (e) => {
              state.uploadRawContent = e.target.value;
              if (!state.uploadFilename) state.uploadFilename = 'pasted-export.md';
            },
          })
        ),
        h(
          'div',
          { class: 'row row--between' },
          h('span', { class: 'muted', style: { fontSize: '0.8rem' } }, state.uploadFilename ? `Selected: ${state.uploadFilename}` : 'No file chosen yet'),
          h(
            'button',
            {
              type: 'button',
              class: 'btn btn--primary',
              disabled: state.busy || (!state.uploadRawContent && !state.uploadBase64),
              onClick: () => extractCourse(''),
            },
            state.busy ? 'Extracting…' : 'Extract & Quarantine via MCP'
          )
        )
      );
    } else {
      sourceBody = h(
        'div',
        { class: 'card stack' },
        h(
          'div',
          { class: 'card-header' },
          h(
            'div',
            null,
            h('h3', { class: 'card-title' }, 'Official Blackboard Learn REST API Connector'),
            h('p', { class: 'card-subtitle' }, 'HTTPS-only validation, 5-second timeout, strict bearer-token scrubbing (never logged or echoed)')
          ),
          activeInst.id !== 'custom' && activeDomain ? chip(activeDomain, 'emerald') : null
        ),
        disclosure('bb-connection', 'Connection & credentials', [h(
          'div',
          { class: 'row' },
          h(
            'div',
            { class: 'field' },
            h('label', { class: 'field-label', for: 'bb-rest-url' }, 'Blackboard Learn Base URL (HTTPS)'),
            h('input', {
              id: 'bb-rest-url',
              type: 'url',
              class: 'input',
              value: state.baseUrl,
              placeholder: 'https://vle.university.ac.uk',
              onInput: (e) => {
                state.baseUrl = e.target.value;
              },
            })
          ),
          h(
            'div',
            { class: 'field' },
            h('label', { class: 'field-label', for: 'bb-rest-token' }, 'OAuth2 Bearer Token'),
            h('input', {
              id: 'bb-rest-token',
              type: 'password',
              class: 'input',
              value: state.bearerToken,
              placeholder: 'Paste institution API token',
              autocomplete: 'off',
              onInput: (e) => {
                state.bearerToken = e.target.value;
              },
            })
          )
        )], { id: 'bb-connection-disclosure', hint: activeDomain || null, autoOpen: Boolean(state.errorMsg) && state.errorMsg !== lastShownError }),
        h(
          'div',
          { class: 'row' },
          h(
            'button',
            { type: 'button', class: 'btn btn--primary', disabled: state.busy, onClick: fetchCourses },
            state.busy ? 'Connecting…' : 'Fetch Courses via REST MCP'
          )
        )
      );
    }

    // Extraction Preview & Prompt-Injection Quarantine Panel
    const previewCard = pack
      ? h(
          'div',
          { class: 'card card--highlight stack' },
          h(
            'div',
            { class: 'card-header' },
            h(
              'div',
              null,
              h('h3', { class: 'card-title' }, `Extracted Viva Pack: ${pack.course_code || ''} — ${pack.title || 'Assignment'}`),
              h(
                'div',
                { class: 'row', style: { marginTop: '6px' } },
                pack.institution_name ? chip(pack.institution_name, 'indigo') : null,
                pack.vle_url ? chip(extractDomain(pack.vle_url), 'sky') : null
              ),
              h('p', { class: 'card-subtitle' }, pack.description || 'Sanitized rubric criteria and student submission ready for Ownword')
            ),
            h(
              'button',
              {
                type: 'button',
                class: 'btn btn--emerald',
                disabled: state.syncing,
                onClick: syncAndStartViva,
              },
              state.syncing ? 'Syncing…' : 'Sync to Ownword → Start Live Viva'
            )
          ),

          blockedCount > 0
            ? h(
                'div',
                { class: 'banner banner--rose', role: 'alert' },
                h(
                  'div',
                  { class: 'stack', style: { gap: '6px' } },
                  h(
                    'p',
                    { class: 'banner-title' },
                    `🛡️ Prompt-Injection Quarantine Triggered (${blockedCount} untrusted payload${blockedCount === 1 ? '' : 's'} neutralized in Python)`
                  ),
                  h(
                    'p',
                    { class: 'banner-body' },
                    `Blackboard MCP scanned ${(guardrails && guardrails.checked) || guardDetails.length} course block(s): ${passedCount} clean passed, ${blockedCount} malicious payload quarantined before reaching the Examiner or SQLite storage.`
                  ),
                  blockedDetails.length > 0
                    ? h(
                        'ul',
                        { class: 'dossier-list' },
                        blockedDetails.map((d) =>
                          h(
                            'li',
                            { class: 'mono' },
                            typeof d === 'string'
                              ? d
                              : `[${d.item_id || d.source || 'attachment'}${d.label ? ` · ${d.label}` : ''}] ${d.reason || d.rule || 'Injection quarantined'}${d.snippet || d.excerpt ? ` — "${d.snippet || d.excerpt}"` : ''}`
                          )
                        )
                      )
                    : null
                )
              )
            : h(
                'div',
                { class: 'banner banner--emerald', role: 'status' },
                h(
                  'div',
                  null,
                  h('p', { class: 'banner-title' }, '✓ Prompt-Injection Sanitizer Passed'),
                  h(
                    'p',
                    { class: 'banner-body' },
                    `Scanned ${(guardrails && guardrails.checked) || 1} Blackboard content block(s) — zero active injection payloads.`
                  )
                )
              ),

          disclosure('bb-evidence', 'Extracted evidence', h(
            'div',
            { class: 'split-grid' },
            h(
              'div',
              { class: 'stack' },
              h('h4', { class: 'card-title', style: { fontSize: '0.88rem' } }, `Rubric Criteria (${(pack.rubric || []).length})`),
              (pack.rubric || []).map((r) =>
                h(
                  'div',
                  { class: 'kpi-card' },
                  h('div', { class: 'row row--between' }, h('strong', null, r.name), chip(`${r.weight ?? 25}%`, 'indigo')),
                  h('div', { class: 'muted', style: { fontSize: '0.8rem' } }, r.criteria || '')
                )
              )
            ),
            h(
              'div',
              { class: 'stack' },
              h('h4', { class: 'card-title', style: { fontSize: '0.88rem' } }, 'Extracted Student Submission Preview'),
              h('pre', { class: 'code-block', style: { maxHeight: '280px' } }, pack.sample_submission || '(No submission text found)')
            )
          ), { id: 'bb-evidence-disclosure', hint: `${(pack.rubric || []).length} criteria` })
        )
      : null;

    // Collapsible JSON-RPC 2.0 Tool Trace Table
    const traceCard = disclosure(
      'bb-trace',
      `Connection activity (${state.traces.length} call${state.traces.length === 1 ? '' : 's'})`,
      h(
        'div',
        { class: 'table-wrap' },
        state.traces.length > 0
          ? h(
              'table',
              { class: 'data-table' },
              h(
                'thead',
                null,
                h(
                  'tr',
                  null,
                  h('th', null, 'Protocol'),
                  h('th', null, 'Method'),
                  h('th', null, 'MCP Tool'),
                  h('th', null, 'Status'),
                  h('th', null, 'Latency')
                )
              ),
              h(
                'tbody',
                null,
                state.traces.map((t) =>
                  h(
                    'tr',
                    null,
                    h('td', { class: 'mono' }, `jsonrpc ${t.jsonrpc || '2.0'}`),
                    h('td', { class: 'mono' }, t.method || 'tools/call'),
                    h('td', { class: 'mono' }, t.tool || '—'),
                    h('td', null, chip(t.status || 'ok', t.status === 'error' ? 'rose' : 'emerald')),
                    h('td', { class: 'mono' }, formatMs(t.latency_ms))
                  )
                )
              )
            )
          : h('div', { class: 'empty-state' }, 'Interact with Blackboard MCP above to inspect live JSON-RPC 2.0 traces.')
      ),
      { id: 'bb-trace-disclosure', autoOpen: traceErrors > lastTraceErrors }
    );
    lastTraceErrors = traceErrors;

    const setupDisclosure = disclosure('bb-setup', 'Choose your university', topBanner,
      { id: 'bb-setup-disclosure', hint: activeInst.name });
    const sourceDisclosure = disclosure('bb-source', 'Import a course or submission',
      h('div', { class: 'stack' }, sourceSwitcher, sourceBody),
      { id: 'bb-source-disclosure', hint: (getSources().find((s) => s.id === state.source) || {}).title || null });
    const previewDisclosure = pack
      ? disclosure('bb-preview', 'Extracted pack & preview', previewCard,
          { id: 'bb-preview-disclosure', hint: pack.course_code || null, autoOpen: pack !== lastShownPack })
      : null;
    lastShownPack = pack;
    lastShownError = state.errorMsg;

    append(
      root,
      h(
        'div',
        { class: 'stack page-stack' },
        pageHead('02', 'Import Course', 'Pick your university, then load a rubric and submission from the sandbox, an export file or Blackboard.'),
        state.errorMsg
          ? h('div', { class: 'banner banner--rose', role: 'alert' }, h('p', { class: 'banner-body' }, state.errorMsg))
          : null,
        state.infoMsg
          ? h('div', { class: 'banner banner--emerald', role: 'status' }, h('p', { class: 'banner-body' }, state.infoMsg))
          : null,
        setupDisclosure,
        sourceDisclosure,
        previewDisclosure,
        traceCard
      )
    );
  }

  return {
    init: () => loadStatusAndCourses(),
  };
}
