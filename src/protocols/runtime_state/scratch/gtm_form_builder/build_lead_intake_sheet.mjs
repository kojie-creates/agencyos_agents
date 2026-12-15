import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const outputDir = path.resolve("deliverables/sprint/generated");
await fs.mkdir(outputDir, { recursive: true });

const workbook = Workbook.create();

const responses = workbook.worksheets.add("Lead Responses");
const builder = workbook.worksheets.add("Form Builder");
const options = workbook.worksheets.add("Dropdown Options");
const guide = workbook.worksheets.add("Usage Guide");

const fields = [
  ["Timestamp", "Auto-filled by Google Forms", "Short answer", "Automatic", "When response was submitted"],
  ["Date sourced", "Date the lead was found or qualified", "Date", "Required", "Used for daily accountability"],
  ["Owner", "Who owns follow-up", "Dropdown", "Required", "Amelie; Kojie"],
  ["Geography", "Territory or region", "Dropdown", "Required", "East of Mississippi; West of Mississippi; EU; UK; Canada; Brazil; New Zealand; Australia; Other"],
  ["Bucket", "Lead category", "Dropdown", "Required", "Referral partner; Potential client; VC / angel / investor; Journalist / analyst; First Nations / Indigenous data contact; Other"],
  ["Name", "Person name", "Short answer", "Required", ""],
  ["Organization", "Company, fund, publication, community, or institution", "Short answer", "Required", ""],
  ["Title", "Role or job title", "Short answer", "Required", ""],
  ["URL", "Profile, article, company, or source URL", "Short answer", "Required", ""],
  ["Source", "Where the lead came from", "Dropdown", "Required", "LinkedIn; BlueSky; X / Twitter; Event page; VC portfolio; Journalist byline; Community; Warm network; Search; Other"],
  ["Why relevant", "One true reason this person is worth contacting", "Paragraph", "Required", ""],
  ["Pain hypothesis", "Likely risk, compliance, proof, or data-sovereignty pain", "Paragraph", "Required", ""],
  ["Persona", "Buyer or audience lane", "Dropdown", "Required", "CFO; CISO; General Counsel; Founder-CEO; Indigenous Data Steward / Data Governance Lead; Referral partner; Investor / advisor; Journalist / analyst; Other"],
  ["Message angle", "Primary outreach angle", "Dropdown", "Required", "Buyer risk; Partner liability; Investor portfolio risk; Journalist story; Sovereignty authority; Founder credibility; Proof/control gap; Other"],
  ["Asset to send", "Lightest useful next asset", "Dropdown", "Required", "Free AI Action Gap assessment; Guide/checklist; 15-minute call; Event invite; Demo clip; $199 report sample; EVF / demo / pilot path; Source material; None yet"],
  ["Status", "Current lead state", "Dropdown", "Required", "sourced; queued; sent; replied; booked; assessment_started; report_pitched; report_sold; partner_active; not_now; no_fit; follow_up_due"],
  ["Next action", "Specific next action", "Paragraph", "Required", ""],
  ["Last touch", "Most recent outreach date", "Date", "Optional", ""],
  ["Reply / objection", "Exact reply language or objection", "Paragraph", "Optional", ""],
  ["Follow-up date", "Next follow-up date", "Date", "Optional", ""],
];

responses.getRange("A1:T1").values = [fields.map((field) => field[0])];
responses.getRange("A1:T1").format = {
  fill: "#F1F3F4",
  font: { bold: true, color: "#111111" },
  wrapText: true,
  borders: { preset: "bottom", style: "thin", color: "#C7C7C7" },
};
responses.getRange("A:T").format.wrapText = true;
responses.freezePanes.freezeRows(1);
responses.getRange("A:A").format.columnWidth = 20;
responses.getRange("B:D").format.columnWidth = 24;
responses.getRange("E:G").format.columnWidth = 26;
responses.getRange("H:H").format.columnWidth = 42;
responses.getRange("I:I").format.columnWidth = 24;
responses.getRange("J:K").format.columnWidth = 44;
responses.getRange("L:O").format.columnWidth = 30;
responses.getRange("P:P").format.columnWidth = 44;
responses.getRange("Q:Q").format.columnWidth = 18;
responses.getRange("R:R").format.columnWidth = 44;
responses.getRange("S:S").format.columnWidth = 18;
responses.getRange("B:B").format.numberFormat = "yyyy-mm-dd";
responses.getRange("R:T").format.numberFormat = "yyyy-mm-dd";

builder.getRange("A1:E1").values = [["Google Form Field", "Purpose", "Question Type", "Required?", "Options / Notes"]];
builder.getRange("A2:E21").values = fields;
builder.getRange("A1:E1").format = {
  fill: "#F1F3F4",
  font: { bold: true, color: "#111111" },
  wrapText: true,
  borders: { preset: "bottom", style: "thin", color: "#C7C7C7" },
};
builder.getRange("A:E").format.wrapText = true;
builder.freezePanes.freezeRows(1);
builder.getRange("A:A").format.columnWidth = 30;
builder.getRange("B:B").format.columnWidth = 46;
builder.getRange("C:D").format.columnWidth = 18;
builder.getRange("E:E").format.columnWidth = 72;

const optionLists = [
  ["Owner", "Amelie", "Kojie"],
  ["Geography", "East of Mississippi", "West of Mississippi", "EU", "UK", "Canada", "Brazil", "New Zealand", "Australia", "Other"],
  ["Bucket", "Referral partner", "Potential client", "VC / angel / investor", "Journalist / analyst", "First Nations / Indigenous data contact", "Other"],
  ["Source", "LinkedIn", "BlueSky", "X / Twitter", "Event page", "VC portfolio", "Journalist byline", "Community", "Warm network", "Search", "Other"],
  ["Persona", "CFO", "CISO", "General Counsel", "Founder-CEO", "Indigenous Data Steward / Data Governance Lead", "Referral partner", "Investor / advisor", "Journalist / analyst", "Other"],
  ["Message angle", "Buyer risk", "Partner liability", "Investor portfolio risk", "Journalist story", "Sovereignty authority", "Founder credibility", "Proof/control gap", "Other"],
  ["Asset to send", "Free AI Action Gap assessment", "Guide/checklist", "15-minute call", "Event invite", "Demo clip", "$199 report sample", "EVF / demo / pilot path", "Source material", "None yet"],
  ["Status", "sourced", "queued", "sent", "replied", "booked", "assessment_started", "report_pitched", "report_sold", "partner_active", "not_now", "no_fit", "follow_up_due"],
];

options.getRange("A1:M1").values = [["Field", "Option 1", "Option 2", "Option 3", "Option 4", "Option 5", "Option 6", "Option 7", "Option 8", "Option 9", "Option 10", "Option 11", "Option 12"]];
options.getRange(`A2:M${optionLists.length + 1}`).values = optionLists.map((row) => {
  const padded = [...row];
  while (padded.length < 13) padded.push("");
  return padded;
});
options.getRange("A1:M1").format = {
  fill: "#F1F3F4",
  font: { bold: true, color: "#111111" },
  wrapText: true,
  borders: { preset: "bottom", style: "thin", color: "#C7C7C7" },
};
options.getRange("A:M").format.wrapText = true;
options.freezePanes.freezeRows(1);
options.getRange("A:A").format.columnWidth = 24;
options.getRange("B:M").format.columnWidth = 28;

guide.getRange("A1:D1").values = [["Step", "Action", "Owner", "Notes"]];
guide.getRange("A2:D9").values = [
  ["1", "Create a new Google Form named OBEXGATE GTM Lead Intake", "Amelie / Kojie", "Use the Form Builder tab for question labels and types."],
  ["2", "Add every field from the Form Builder tab", "Amelie / Kojie", "Use dropdown options from Dropdown Options."],
  ["3", "Mark Required fields as required", "Amelie / Kojie", "Keep Last touch, Reply / objection, and Follow-up date optional."],
  ["4", "Open Responses in the Form", "Amelie / Kojie", "Choose Link to Sheets."],
  ["5", "Select this spreadsheet or create the response sheet Google offers", "Amelie / Kojie", "If Google creates a separate response tab, keep this workbook as the master template."],
  ["6", "Use one form submission per lead", "Both", "Do not batch multiple leads into one response."],
  ["7", "Review Tracker at end of day", "Both", "Roll daily totals into deliverables/sprint/TRACKER.md."],
  ["8", "Export as Excel only when needed", "Either", "Google Sheets: File > Download > Microsoft Excel (.xlsx)."],
];
guide.getRange("A1:D1").format = {
  fill: "#F1F3F4",
  font: { bold: true, color: "#111111" },
  wrapText: true,
  borders: { preset: "bottom", style: "thin", color: "#C7C7C7" },
};
guide.getRange("A:D").format.wrapText = true;
guide.freezePanes.freezeRows(1);
guide.getRange("A:A").format.columnWidth = 10;
guide.getRange("B:B").format.columnWidth = 44;
guide.getRange("C:C").format.columnWidth = 20;
guide.getRange("D:D").format.columnWidth = 60;

const preview = await workbook.render({
  sheetName: "Lead Responses",
  range: "A1:T8",
  scale: 1,
  format: "png",
});
await fs.writeFile(path.join(outputDir, "obexgate_gtm_lead_intake_preview.png"), new Uint8Array(await preview.arrayBuffer()));

const inspect = await workbook.inspect({
  kind: "workbook,sheet,table",
  maxChars: 4000,
  tableMaxRows: 5,
  tableMaxCols: 8,
});
console.log(inspect.ndjson);

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
const out = path.join(outputDir, "obexgate_gtm_lead_intake_google_form_sheet.xlsx");
await xlsx.save(out);
console.log(out);
