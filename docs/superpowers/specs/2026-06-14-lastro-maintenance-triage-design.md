# Lastro — AI Maintenance Triage for Brazilian Rentals

**Design spec** · 2026-06-14 · working name: **Lastro**
Status: approved for implementation planning · Context: AI hackathon, ~24h build budget

---

## 1. Problem

In the Brazilian rental market, a maintenance/repair request travels a slow human relay chain:

```
inquilino → imobiliária → equipe de manutenção → proprietário → ...and back
```

Each hop adds delay and lost context. The tenant waits, the landlord gets a vague secondhand
report, and nobody knows who is responsible for paying. The friction is worst around the
single most disputed question: **who pays — landlord or tenant?**

## 2. Solution (one sentence)

A **tenant-first** app where an AI runs a smart intake (chat + photo), turns a vague complaint
into a complete **decision-ready package** — triage, a **responsibility verdict grounded in the
Lei do Inquilinato (8.245/91)**, and a cost estimate — and hands the landlord a one-tap decision,
collapsing the human relay chain into a single intelligent hop. The landlord keeps the final word.

## 3. Goals & Non-Goals

**Goals**
- Demonstrate the AI collapsing the relay chain end-to-end (tenant → AI → landlord) in a live demo.
- Make the **responsibility verdict (Lei do Inquilinato)** the unmistakable "wow."
- Keep the landlord's final-word authority explicit.
- Provide a human safety net (imobiliária mediation) when parties disagree.

**Non-Goals (explicit YAGNI for 24h)**
- No authentication / user accounts.
- No real database (in-memory + seed JSON).
- No real vendor marketplace, scheduling, or payments (execution stage is mocked).
- No multi-photo/video, no historical-ticket correlation (reserved — see §7 and §18).
- No multi-turn AI conversation loop (single triage call; chat is a thin shell).

## 4. Constraints

- **Time:** ~24 hours. Scope is ruthlessly sliced (§15).
- **Frontend:** React + TypeScript.
- **Backend:** Python + FastAPI.
- **LLM:** provider-agnostic behind one interface. Default to a **mock** during dev; a **free**
  provider (e.g. Gemini) for daytime iteration; **Anthropic Claude** wired only for the final MVP
  presentation. Selected by env var `LLM_PROVIDER`.

## 5. Primary users & flow

Primary user: **the tenant (inquilino)**. Secondary: **landlord (proprietário)** decides;
**imobiliária** mediates only on dispute.

```
1 · Inquilino        2 · AI Smart Intake (HERO, 1 call)     3 · Proprietário        4 · Execução
reports problem  →   category · severity · likely cause  →  reads the case,      →  schedule vendor,
(chat + photo)       · RESPONSIBILITY (Lei 8.245/91)         decides in ~10s         notify tenant
                     · cost estimate                         (aprovar/recusar/        (seed/mock)
                                                              pedir info)
```

The imobiliária is intentionally **absent from the happy path** — the AI plays the role its
back-and-forth used to. It re-enters only as the **mediator** when a decision is contested (§9).

## 6. Architecture

```
React + TS (SPA)  ──HTTP/JSON──►  FastAPI
  - Chat intake screen                - /api/requests (create + triage)
  - Decision card screen              - /api/requests/{id} (read)
  - Tenant status screen              - /api/requests/{id}/decision
  - Mediator inbox screen             - /api/requests/{id}/contest
                                      - /api/requests/{id}/mediate
                                            │
                                            ▼
                                   LLMProvider (interface)
                                   ├─ MockProvider     (default; on-stage safety net)
                                   ├─ GeminiProvider   (free dev)
                                   └─ AnthropicProvider (Claude; final MVP)
                                            │
                                   In-memory store + seed.json
                                   (property, lease, landlord)
```

Design principle: each unit has one job and a clear interface. The LLM layer is fully swappable;
the rest of the system depends only on the `DecisionPackage` shape, never on a specific provider.

## 7. The `DecisionPackage` contract (crux)

Output of the single AI call; rendered directly by the landlord's decision card.
**Field names in English (code convention); content in Portuguese (what users read).**

```jsonc
{
  "summary": "Vazamento sob a pia da cozinha, água acumulando no armário inferior.",
  "category": "encanamento",          // encanamento | eletrica | estrutural |
                                      // eletrodomestico | infiltracao | acabamento | outros
  "severity": "alta",                 // baixa | media | alta | emergencia
  "likely_cause": "Sifão ou conexão flexível solta / vedação ressecada.",

  "responsibility": {                 // ⭐ the differentiator
    "party": "proprietario",          // proprietario | inquilino | compartilhado | indefinido
    "confidence": 0.74,               // 0.0–1.0
    "rationale": "Defeito hidráulico preexistente; reparo cabe ao locador. Sem indício de mau uso.",
    "legal_basis": "Lei do Inquilinato 8.245/91, art. 22, I"
  },

  "cost_estimate": { "min_brl": 120, "max_brl": 350,
                     "basis": "Visita de encanador + troca de sifão/vedação." },

  "recommended_action": "Acionar encanador para inspecionar e trocar sifão/vedação.",
  "recommended_vendor_type": "encanador",
  "tenant_mitigation": "Feche o registro sob a pia e use um balde até o reparo.",

  "clarifying_questions": [ "Há quanto tempo está vazando?" ],   // display-only, not a loop
  "confidence_overall": "media",      // baixa | media | alta — drives UI emphasis

  "reserved": {                       // intentionally inert; signals roadmap, NOT unfinished work
    "related_history": [],            // would link recurring/related past requests & chats
    "vistoria_reference": null,       // would cite the move-in inspection as responsibility evidence
    "escalation_channel": null        // would route urgent cases (e.g. gas leak) to emergency contact
  }
}
```

The `reserved` block is a deliberate product signal: extension points modeled now, built later.

## 8. API contract

Validated with Pydantic models. All bodies/responses JSON unless noted.

| Method & path | Body | Effect | Returns |
|---|---|---|---|
| `POST /api/requests` | `{ description, photo (base64), property_id="apt-101" }` | Load seed context → `llm.triage(...)` → build package → store with status `aguardando_decisao` | `{ request_id, status, package }` |
| `GET /api/requests/{id}` | — | Read one request | `{ request_id, status, description, media, package, decision?, contest?, mediation? }` |
| `POST /api/requests/{id}/decision` | `{ decision: aprovar\|recusar\|pedir_info, note? }` | Landlord acts → status `aprovado` / `recusado` / `info_solicitada` | updated request |
| `POST /api/requests/{id}/contest` | `{ by: inquilino\|proprietario, reason }` | Status `contestado`, auto-route to `em_mediacao` | updated request |
| `POST /api/requests/{id}/mediate` | `{ resolution: aprovar\|recusar, note }` | Imobiliária resolves → terminal status, `mediated=true` | updated request |
| `GET /api/requests` *(optional/stretch)* | — | List requests (mediator inbox) | `[request, ...]` |

## 9. Status machine

```
                          ┌──→ aprovado ──┐
 aguardando_decisao ──────┤                ├──(qualquer parte contesta)──→ contestado
        ▲                 └──→ recusado ──┘                                     │
        │                                                            safety net │
        └── info_solicitada ←── pedir_info                                      ▼
              (inquilino responde)                          em_mediacao  (imobiliária = mediador)
                                                                                │
                                                       mediador decide:         ▼
                                                          aprovado | recusado  (final · mediated=true)
```

- `info_solicitada` returns to `aguardando_decisao` once the tenant answers.
- A decision (`aprovado`/`recusado`) may be contested once → mediation → terminal (cannot be
  contested again).
- Stage-4 execution statuses ("encanador agendado", etc.) are static/mock.

## 10. Data model & seed data

- **Store:** in-memory `dict[request_id → Request]`. Server restart wipes requests (acceptable for demo).
- **`Request`:** `request_id`, `property_id`, `description`, `media: [{type, ref}]`, `package`,
  `status`, optional `decision {decision, note}`, optional `contest {by, reason}`,
  optional `mediation {resolution, note}`, timestamps.
- **`seed.json`:** one property (`apt-101`) with `lease` terms and a `landlord` and `tenant`
  identity. Gives the AI contract context for the responsibility verdict; also feeds the UI headers.

## 11. LLM provider layer & robustness

```python
class LLMProvider(Protocol):
    def triage(self, description: str, image_b64: str | None,
               context: PropertyContext) -> DecisionPackage: ...
```

- **MockProvider** (default, `LLM_PROVIDER=mock`): keyword-aware canned package
  ("vaza"→encanamento, "tomada/curto"→elétrica, else genérico). Zero cost, instant,
  and the **on-stage safety net**.
- **GeminiProvider** (`gemini`): free-tier, daytime iteration.
- **AnthropicProvider** (`anthropic`): Claude with vision; forces valid JSON via tool/function
  schema. Wired for the final MVP only.

**Robustness:** validate output against the Pydantic `DecisionPackage`; on parse/validation
failure → retry once → else fall back to the mock package with `confidence_overall: "baixa"`.
**The demo never crashes mid-pitch.** Provider + API keys come from `.env`.

## 12. Screens (4)

1. **Tenant chat intake** *(chosen: conversational)* — thin chat shell: static AI greeting →
   user describes problem → static "mande uma foto" → attach → **"Analisar"** fires the single
   triage call. No multi-turn AI loop.
2. **Landlord decision card** *(chosen: evidence-first)* — builds the case in order:
   photo + summary + badges → likely cause → **responsibility verdict (party, confidence,
   rationale, legal basis)** → cost → recommended action → **then** the buttons
   (Aprovar / Recusar / Pedir info). Ordering deliberately makes the landlord read the legal
   case before deciding, foregrounding the wow.
3. **Tenant status + Contestar** — timeline (Enviado → Triagem da IA → decisão). In the
   `recusado` state, shows a **"Contestar → mediação da imobiliária"** off-ramp. Happy path
   shows "Aprovado · encanador agendado".
4. **Mediator inbox (imobiliária)** — minimal list; appears only for `contestado` cases; shows
   the AI verdict summary and resolve buttons (Aprovar mediado / Manter recusa / Ver caso).

## 13. Error handling & demo safety net

- LLM failure → retry once → mock fallback (§11); never a stack trace on stage.
- Missing/oversized photo → triage proceeds text-only (vision optional).
- Unknown `property_id` → fall back to `apt-101` seed.
- Invalid state transition (e.g., mediate before contest) → `409` with a clear message.
- Network/server down on stage → `LLM_PROVIDER=mock` keeps the full flow demonstrable offline.

## 14. Testing approach

- **Backend:** pytest on (a) status-machine transitions including contest→mediation and illegal
  transitions; (b) Pydantic validation + the retry/fallback path (inject a failing provider,
  assert mock fallback with `confidence_overall="baixa"`); (c) MockProvider keyword routing.
- **Contract:** one test asserting `POST /api/requests` returns a schema-valid `DecisionPackage`.
- **Frontend:** lightweight — render the decision card from a fixture package; assert the
  responsibility block and buttons appear. Manual click-through for the happy path.

## 15. 24h scope slicing

- **Must finish (hero):** chat intake → `POST /api/requests` (MockProvider) → evidence-first
  decision card → `decision` endpoint → tenant status happy path. Seed data + provider interface.
- **Should:** contest → mediation thin slice (button + 2 endpoints + minimal mediator inbox).
- **Final-hour swap:** flip `LLM_PROVIDER=anthropic` and validate the real Claude call on the
  demo scenario.
- **Cut first if behind:** mediator inbox UI (degrade to a status badge), `GET /api/requests` list,
  frontend tests.

## 16. Demo narrative

1. Open as the tenant; chat-report "a pia tá vazando", attach a photo, tap **Analisar**.
2. Cut to the landlord's card: the AI already triaged it and **ruled it the landlord's
   responsibility, citing Lei 8.245/91** — with a cost range. Landlord taps **Recusar**.
3. Tenant sees the refusal and taps **Contestar**; it routes to the **imobiliária**, who mediates.
4. Close on the contrast: what used to be days of relayed messages took one screen and one tap.

## 17. Risks & mitigations

| Risk | Mitigation |
|---|---|
| "Where's the AI?" (looks like a ticket app) | Responsibility verdict + legal citation is visibly model-driven; evidence-first card foregrounds it. |
| Live LLM fails on stage | Mock provider default; one-env-var swap; retry+fallback. |
| Two-language wiring tax (TS/Python) | Define the JSON contract (§7–8) first; frontend builds against MockProvider. |
| Legal verdict is touchy/wrong | Show `confidence`; evidence-first framing; Contestar→mediation off-ramp as the honest answer. |
| Scope overrun in 24h | Strict slicing (§15); happy path protected before secondary paths. |

## 18. Future / reserved (roadmap)

Multi-photo/video intake; correlation of recurring issues (`related_history`); move-in
`vistoria` as responsibility evidence; emergency `escalation_channel`; real scheduling and
vendor dispatch; imobiliária/landlord accounts; persistence; analytics on resolution time.
