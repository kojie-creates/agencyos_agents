# AI Group Lead Capture - Supabase Draft

**Date:** 2026-05-09  
**Purpose:** Capture referrals, demo requests, investor/community intros, and partner interest from the AI group talk.

---

## Table

```sql
create table if not exists ai_group_leads (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),

  source_event text not null default 'Artificial Intelligence (AI) speaker session',
  source_date date,

  contact_name text,
  contact_email text,
  contact_linkedin text,
  organization text,
  role_title text,

  lead_type text not null default 'unclear',
  -- buyer | referrer | investor_path | community_organizer | partner_interest | grant_contact | unclear

  sector text,
  -- healthcare | finance | government | enterprise_ai | compliance | investor | grant | other

  workflow_interest text,
  -- customer-credit-decision | regulatory-doc-review | evf_docx_upload | other

  referral_target_name text,
  referral_target_org text,
  referral_target_role text,
  referral_notes text,

  demo_requested boolean not null default false,
  calendly_sent boolean not null default false,
  calendly_url text default 'https://calendly.com/niti-logic/obexgate-info-call',

  investor_or_community_intro boolean not null default false,
  partner_interest boolean not null default false,
  grant_or_sbir_interest boolean not null default false,

  follow_up_owner text,
  -- kojie | amelie | both

  follow_up_status text not null default 'open',
  -- open | same_day_sent | waiting | second_touch_sent | booked | closed | stale

  same_day_follow_up_at timestamptz,
  second_follow_up_due_at timestamptz,
  second_follow_up_sent_at timestamptz,

  notes text,
  metadata jsonb not null default '{}'::jsonb
);

create index if not exists ai_group_leads_type_idx on ai_group_leads (lead_type);
create index if not exists ai_group_leads_follow_up_idx on ai_group_leads (follow_up_status, second_follow_up_due_at);
create index if not exists ai_group_leads_source_idx on ai_group_leads (source_event, source_date);

create or replace function set_ai_group_leads_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

drop trigger if exists ai_group_leads_updated_at on ai_group_leads;
create trigger ai_group_leads_updated_at
before update on ai_group_leads
for each row execute function set_ai_group_leads_updated_at();
```

---

## Capture Rules

Create one row per person or offered referral.

Use `lead_type`:

- `buyer` - they may buy or represent a buying organization.
- `referrer` - they know someone useful.
- `investor_path` - they can introduce investors or strategic funders.
- `community_organizer` - they can create speaking/community access.
- `partner_interest` - they asked about the referral partner programme.
- `grant_contact` - they know SBIR/grant/funding paths.
- `unclear` - capture now, classify later.

Use `follow_up_owner`:

- `kojie` - speaker opportunity, technical/product proof, investor/community exploration.
- `amelie` - commercial relationship, buyer booking, Niti Logic relationship.
- `both` - high-value lead, demo booking, partner or investor path.

---

## Manual Intake Template

```md
Name:
Org:
Role:
Email/LinkedIn:
Lead type:
Sector:
Workflow mentioned:
Demo requested:
Referral offered:
Investor/community intro:
Partner interest:
Grant/SBIR interest:
Follow-up owner:
Notes:
```

---

## Follow-Up SLA

Same day:

- send thanks,
- mention the exact offer/referral/question,
- include Calendly if demo is relevant.

48 hours:

- follow up only where a concrete next step exists,
- ask for the intro/demo/booking directly,
- avoid generic check-ins.

