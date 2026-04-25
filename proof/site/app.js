const proofData = {
  headlineCards: [
    {
      label: "Installed Runtime",
      value: "98.0% exact",
      copy: "Temple beat the flat baseline on the strongest repeated local slice."
    },
    {
      label: "Speed To Correct",
      value: "0.334 sec/correct",
      copy: "Temple reduced the time required to reach exact correct answers."
    },
    {
      label: "Auditability",
      value: "PASS",
      copy: "Frozen corpus, fixed settings, shared scoring, and persisted audit traces."
    }
  ],
  installedMetrics: [
    {
      label: "Model",
      value: "gemma2:2b",
      copy: "Strongest repeated local installed-runtime result"
    },
    {
      label: "Temple",
      value: "98.0% exact",
      copy: "185.76 correct/min"
    },
    {
      label: "Baseline",
      value: "88.2% exact",
      copy: "153.32 correct/min"
    },
    {
      label: "Temple Speed",
      value: "0.334 sec/correct",
      copy: "Baseline measured 0.403 sec/correct"
    }
  ],
  fairness: [
    "Same frozen question set",
    "Same frozen source corpus",
    "Same model settings",
    "Shared exact-match scoring",
    "Order-bias control",
    "Audit rows persisted",
    "Publication freeze enforced",
    "Whole-pipeline comparison declared honestly"
  ],
  providers: [
    {
      name: "OpenAI",
      model: "gpt-4.1-mini",
      temple: "20/20 · 0.988 sec/correct",
      baseline: "18/20 · 1.666 sec/correct",
      verdict: "Temple won accuracy and speed.",
      kind: "win"
    },
    {
      name: "xAI",
      model: "grok-3-mini",
      temple: "20/20 · 7.265 sec/correct",
      baseline: "18/20 · 12.333 sec/correct",
      verdict: "Temple won accuracy and speed.",
      kind: "win"
    },
    {
      name: "Anthropic Haiku",
      model: "claude-haiku-4-5-20251001",
      temple: "20/20 · 1.101 sec/correct",
      baseline: "18/20 · 1.655 sec/correct",
      verdict: "Temple won accuracy and speed.",
      kind: "win"
    },
    {
      name: "Anthropic Sonnet",
      model: "claude-sonnet-4-6",
      temple: "20/20 · 4.995 sec/correct",
      baseline: "18/20 · 2.594 sec/correct",
      verdict: "Temple won accuracy, but lost on speed.",
      kind: "mixed"
    }
  ],
  claim:
    "On the frozen Temple benchmark, the real installed C-backed Temple runtime repeatedly beat the no-Temple baseline on the tested local gemma2:2b slice, and the Temple method also showed successful backend broadening across OpenAI, xAI, and Anthropic in proof-harness API checks.",
  limits: [
    "The main frozen corpora are synthetic and exact-answer oriented.",
    "The strongest local installed-runtime claim is currently on the local Ollama path.",
    "API broadening lives in the proof harness, not yet in the installed runtime surface.",
    "Temple has strong evidence here, but not universal proof for every workflow or runtime target."
  ]
};

function renderCards() {
  const heroProof = document.getElementById("heroProof");
  proofData.headlineCards.forEach((item) => {
    const card = document.createElement("article");
    card.className = "proof-card";
    card.innerHTML = `<span>${item.label}</span><strong>${item.value}</strong><small>${item.copy}</small>`;
    heroProof.appendChild(card);
  });

  const installed = document.getElementById("installedMetrics");
  proofData.installedMetrics.forEach((item) => {
    const card = document.createElement("article");
    card.className = "metric";
    card.innerHTML = `<span>${item.label}</span><strong>${item.value}</strong><small>${item.copy}</small>`;
    installed.appendChild(card);
  });

  const fairness = document.getElementById("fairnessStack");
  proofData.fairness.forEach((item) => {
    const row = document.createElement("article");
    row.className = "fairness-item";
    row.innerHTML = `
      <div>
        <span class="fairness-label">Rule</span>
        <strong>${item}</strong>
      </div>
      <span class="fairness-badge pass">PASS</span>
    `;
    fairness.appendChild(row);
  });

  const providers = document.getElementById("providerGrid");
  proofData.providers.forEach((item) => {
    const card = document.createElement("article");
    card.className = `provider-card ${item.kind}`;
    card.innerHTML = `
      <span class="provider-label">${item.name}</span>
      <strong class="provider-title">${item.model}</strong>
      <small class="provider-copy">Temple: ${item.temple}</small>
      <small class="provider-copy">Baseline: ${item.baseline}</small>
      <small class="provider-copy">${item.verdict}</small>
    `;
    providers.appendChild(card);
  });

  document.getElementById("claimText").textContent = proofData.claim;

  const limits = document.getElementById("limitsList");
  proofData.limits.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    limits.appendChild(li);
  });
}

window.addEventListener("DOMContentLoaded", renderCards);
