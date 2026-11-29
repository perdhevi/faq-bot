# FAQ expansion — November 10, 2026

Expanded faq.json from 20 to 25 entries. The original is saved as
faq.before-personal-expansion-20261110.json. This note is editorial context,
not part of the bot's answer data.

## Sources and wording

- User-supplied project brief: pdf-mcp implementation, scanned pages/charts,
  page citations, customer separation, and the 3D browser game.
- “Add DeepLearning.AI certificate” (chat ID
  01a1ab77-3409-71a3-b8a6-8f9650fbc1b5): the user supplied their certificate;
  the earlier review confirmed Generative AI for Software Development,
  completed November 3, 2026. The user also supplied LFS201 and LFS211
  course certificates. These are described as training, not professional
  exam credentials. Expiring certificate URLs were not copied.
- “AWS Lab Progression Setup” (6ae817f7-f938-83ec-bb7d-6187590a9f21):
  the user requested focused troubleshooting labs and a mix of Terraform
  and CloudFormation. The FAQ describes plans, not completed labs.
- “Build AWS SAA-C03 study dashboard”
  (01a1b302-b903-7363-8a41-a23871368051): user explicitly described SAA-C03
  preparation. The FAQ dates this learning status to November 2026.
- “Review JobHunt VPS security” (01a1a9e9-b5a4-7393-afc7-cd74054f17db):
  confirms the personal project and a completed code/deployment review.
  No security certification or production-readiness claim was added.
- Existing project README: corrected the chatbot explanation to include
  exact matching and optional local semantic matching.

Existing portfolio, permissions, and maintenance topics received additional
aliases. The pdf-mcp alias moved from the broad portfolio entry to its
dedicated detail entry. Rates, contact details, and matcher code are unchanged.

## Validation

- All 55 existing tests passed, including real MiniLM tests; no tests changed.
- Tuner checks covered multiple phrasings for all five new entries.
- Kubernetes, generic AI, React experience, and office-location probes
  remained unanswered with the real model.
- The real model answers “experience?” with the years entry, while the
  fuzzy-only and fake-embedder tests preserve the two-choice response.
  This behavior also occurs with the backed-up original FAQ.
- Initial pytest run hit sandbox temporary-directory errors; the approved
  rerun outside the sandbox passed. One existing httpx deprecation warning remains.

## Open questions — drafts below are unconfirmed and not in faq.json

1. Does “completed DVA-C02 background” mean passed certification or completed study?
   Unconfirmed draft: “I've completed DVA-C02 study and am preparing for SAA-C03.”
   Confirm the credential and date before claiming certification.
2. What notice period or start date should recruiters expect?
   Unconfirmed draft: “Please contact me to agree on a start date.”
3. Are you willing to sign client NDAs?
   Unconfirmed draft: “I'm open to reviewing an NDA before discussing confidential details.”
4. Are you open to relocation, and what work authorization can you confirm?
   Unconfirmed draft: “My current focus is remote opportunities from Indonesia.”

Refresh the dated learning answer when exam or lab status changes.
