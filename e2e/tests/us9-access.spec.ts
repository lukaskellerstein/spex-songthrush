// US9: every endpoint refuses the wrong role, the wrong family and the wrong teacher.
import { expect, test, type Page } from "@playwright/test";
import { DIRECTOR, PASSWORD, signIn, signOut } from "./helpers";
import { asOffice, asParent, call, discountRule, family, isoDay, smallSchool } from "./school";

type Who = "nobody" | "parent" | "teacher" | "office";
const X = "00000000-0000-0000-0000-000000000001";

// [method, path, who may call it besides the director]
const ENDPOINTS: [string, string, Who[]][] = [
  ...["identity/accounts"].flatMap((p): [string, string, Who[]][] => [["GET", p, ["office"]], ["POST", p, ["office"]]]),
  ["POST", `identity/accounts/${X}/password`, ["office"]],
  ["POST", `identity/accounts/${X}/disable`, ["office"]],
  ...["buildings", "opening-hours", "rooms", "years", "terms", "closed-days", "courses", "availability", "teachers"].flatMap((p): [string, string, Who[]][] => [
    ["POST", `school/${p}`, ["office"]],
    ["PUT", `school/${p}/${X}`, ["office"]],
    ["DELETE", `school/${p}/${X}`, ["office"]],
  ]),
  ["GET", "school/teachers", ["office"]],
  ["GET", "school/families", ["office"]],
  ["POST", "school/families", ["office"]],
  ["POST", "school/students", ["office"]],
  ["PUT", `school/students/${X}`, ["office"]],
  ["POST", `school/families/${X}/leave`, ["office"]],
  ["GET", "school/erasure/held", ["office"]],
  ["GET", "school/groups", ["office", "teacher"]],
  ["POST", "school/groups", ["office"]],
  ["PATCH", `school/groups/${X}`, ["office"]],
  ["GET", "school/enrolments", ["office", "parent"]],
  ["POST", "school/enrolments", ["office"]],
  ["PATCH", `school/enrolments/${X}`, ["office"]],
  ["POST", `school/enrolments/${X}/confirm`, ["office", "parent"]],
  ["POST", `school/enrolments/${X}/leave`, ["office"]],
  ["POST", `school/terms/${X}/confirmation`, ["office"]],
  ["POST", `school/teachers/${X}/cancel-days`, ["office"]],
  ["POST", "school/lessons/cancel", ["office"]],
  ["POST", `school/lessons/${X}/move`, ["office"]],
  ["POST", "school/closed-days/preview", ["office"]],
  ["POST", "school/opening-hours/preview", ["office"]],
  ["GET", "school/lessons", ["office", "teacher", "parent"]],
  ["GET", "school/lessons/unmarked", ["office"]],
  ["PUT", `school/lessons/${X}/marks`, ["office", "teacher"]],
  ["POST", `school/participants/${X}/excuse`, ["office", "parent"]],
  ["GET", "school/applications", ["office"]],
  ["GET", "school/waiting-lists", ["office"]],
  ...["wait", "trial", "offer", "withdraw-offer", "withdraw"].map((a): [string, string, Who[]] => ["POST", `school/applications/${X}/${a}`, ["office"]]),
  ["GET", "school/my/applications", ["parent"]],
  ["POST", `school/offers/${X}/accept`, ["parent"]],
  ["POST", `school/offers/${X}/decline`, ["parent"]],
  ["GET", "school/makeup-offers", ["office", "teacher"]],
  ["POST", "school/makeup-offers", ["office", "teacher"]],
  ["GET", "school/my/makeup-rights", ["parent"]],
  ["POST", "school/makeup-bookings", ["parent"]],
  ["POST", `school/makeup-bookings/${X}/cancel`, ["parent"]],
  ["GET", "school/my/export", ["parent"]],
  ["GET", "billing/catalog", ["office"]],
  ["GET", "billing/prices", ["office"]],
  ["PUT", "billing/prices", []],
  ["GET", "billing/family-discounts", ["office"]],
  ["PUT", "billing/family-discounts", []],
  ["GET", "billing/pay-rates", ["office"]],
  ["POST", "billing/pay-rates", []],
  ["GET", "billing/school-details", ["office"]],
  ["PUT", "billing/school-details", []],
  ["POST", "billing/invoice-runs/preview", ["office"]],
  ["POST", "billing/invoice-runs", ["office"]],
  ["GET", "billing/invoices", ["office", "parent"]],
  ["POST", `billing/invoices/${X}/credit-notes`, ["office"]],
  ["GET", `billing/families/${X}/credit`, ["office"]],
  ["POST", `billing/families/${X}/repayments`, ["office"]],
  ["GET", "billing/unpaid", ["office", "parent"]],
  ["GET", "billing/money-to-repay", ["office"]],
  ["POST", "billing/statements", ["office"]],
  ["GET", "billing/statement-rows", ["office"]],
  ["POST", `billing/statement-rows/${X}/resolve`, ["office"]],
  ["POST", `billing/invoices/${X}/card-payments`, ["parent"]],
  ["GET", `billing/card-payments/${X}`, ["parent"]],
  ["GET", "billing/instruments", ["office"]],
  ["GET", "billing/students", ["office"]],
  ["POST", "billing/instruments", ["office"]],
  ["PATCH", `billing/instruments/${X}`, ["office"]],
  ["GET", "billing/rentals", ["office"]],
  ["POST", "billing/rentals", ["office"]],
  ["POST", `billing/rentals/${X}/return`, ["office"]],
  ["POST", `billing/rentals/${X}/deposit-repaid`, ["office"]],
  ["GET", "billing/months", ["office"]],
  ["POST", "billing/months/2026-01/close", ["office"]],
  ["GET", "billing/months/2026-01/pay.csv", ["office"]],
  ["GET", "billing/reports/unpaid", ["office"]],
  ["GET", `school/reports/students?term_id=${X}`, ["office"]],
  ["GET", "school/reports/rooms?week=2026-10-05", ["office"]],
  ["GET", `school/reports/lessons?term_id=${X}`, ["office"]],
  ["GET", "school/reports/teacher-hours?month=2026-10", ["office"]],
  ["GET", "school/concerts", ["office"]],
  ["POST", "school/concerts", ["office"]],
  ["PUT", `school/concerts/${X}`, ["office"]],
  ["DELETE", `school/concerts/${X}`, ["office"]],
  ["POST", `school/concerts/${X}/preview`, ["office"]],
  ["POST", `school/concerts/${X}/confirm`, ["office"]],
  // Staff read the set-up (contracts/http-api.md).
  ...["buildings", "opening-hours", "rooms", "years", "terms", "closed-days", "courses", "availability"].map((p): [string, string, Who[]] => ["GET", `school/${p}`, ["office", "teacher"]]),
  ["PUT", `school/students/${X}/photo-consent`, ["office", "parent"]],
  ["GET", `school/families/${X}`, ["office", "parent"]],
  ["PUT", `school/families/${X}`, ["office", "parent"]],
  ["POST", `school/makeup-offers/${X}/withdraw`, ["office", "teacher"]],
  ["GET", `billing/invoices/${X}/document`, ["office", "parent"]],
  ["GET", `billing/test-card/${X}`, ["parent"]],
  ...["identity", "school", "billing", "messages"].map((s): [string, string, Who[]] => ["GET", `${s}/lagging`, ["office"]]),
  ["GET", "messages/system-status", ["office"]],
  ["GET", "messages/my/preferences", ["parent"]],
  ["PUT", "messages/my/preferences", ["parent"]],
  ["POST", "messages/announcements/preview", ["office"]],
  ["POST", "messages/announcements", ["office"]],
  ["GET", "messages/messages", ["office"]],
  ["POST", `messages/messages/${X}/retry`, ["office"]],
];

const send = (page: Page, method: string, path: string, data: unknown = {}) =>
  page.request.fetch(`/api/${path}`, { method, data: method === "GET" ? undefined : (data as object), headers: { "X-Requested-With": "e2e" } });

async function refusals(page: Page, who: Who) {
  const wrong: string[] = [];
  for (const [method, path, allowed] of ENDPOINTS) {
    if (allowed.includes(who)) continue;
    const status = (await send(page, method, path)).status();
    if (status !== (who === "nobody" ? 401 : 403)) wrong.push(`${who} ${method} ${path}: ${status}`);
  }
  expect(wrong).toEqual([]);
}

test("no cross-role, cross-family or cross-teacher request succeeds", async ({ page, browser }) => {
  test.setTimeout(120_000);
  await refusals(page, "nobody");
  await asOffice(page);
  const school = await smallSchool(page);
  const mine = await family(page);
  const theirs = await family(page);
  const term = (await call<{ id: string; school_year_id: string; number: number }[]>(page, "school/terms"))[0];
  await call(page, "school/enrolments", {
    student_id: theirs.student.id, course_id: school.course.id, term_id: term.id,
    teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday: 1, start: "08:00",
  });
  const other = await call(page, "school/teachers", { name: `Jiný ${school.id}`, email: `o-${school.id}@e2e.test` });
  const teacherEmail = `acc-${school.id}@e2e.test`;
  await call(page, "identity/accounts", { email: teacherEmail, name: "T", role: "teacher", teacher_id: other.id, password: PASSWORD });
  const lessons = await call<{ id: string; teacher_id: string; students: { participant_id: string }[] }[]>(page, `school/lessons?first=${isoDay(0)}&last=${isoDay(60)}`);
  const lesson = lessons.find((l) => l.teacher_id === school.teacher.id)!;
  await refusals(page, "office");
  await signOut(page);

  // The other family gets a real invoice, to be asked for by the wrong parent.
  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await call(page, "billing/school-details", { name: "Zkušební škola", address: "Smyšlená 1", company_id: "00000000", bank_account: "000000/0000" }, "PUT");
  await expect.poll(async () => (await call<{ courses: { id: string }[] }>(page, "billing/catalog")).courses.map((c) => c.id)).toContain(school.course.id);
  const year = (await call<{ school_year_id: string }[]>(page, "school/terms"))[0].school_year_id;
  for (const course of await call<{ id: string }[]>(page, "school/courses")) {
    await call(page, "billing/prices", { school_year_id: year, course_id: course.id, amount: 7800 }, "PUT");
  }
  await discountRule(page, term);
  await expect.poll(async () => {
    const preview = await call<{ invoices: { family_id: string }[] }>(page, "billing/invoice-runs/preview", { term_id: term.id });
    return preview.invoices.map((i) => i.family_id);
  }, { timeout: 30_000 }).toContain(theirs.familyId);
  await call(page, "billing/invoice-runs", { term_id: term.id });
  const foreign = (await call<{ id: string; family_id: string }[]>(page, "billing/invoices")).find((i) => i.family_id === theirs.familyId)!.id;
  await signOut(page);

  const parent = await (await browser.newContext()).newPage();
  await asParent(parent, mine.email);
  await refusals(parent, "parent");
  for (const [method, path, data] of [
    ["GET", `school/families/${theirs.familyId}`],
    ["PUT", `school/families/${theirs.familyId}`, { language: "cs", contacts: [{ name: "x", email: mine.email }] }],
    ["PUT", `school/students/${theirs.student.id}/photo-consent`, { consent: true }],
    ["POST", `school/participants/${lesson.students[0].participant_id}/excuse`],
  ] as const) {
    expect((await send(parent, method, path, data)).status(), `${method} ${path}`).toBe(404);
  }
  // Another family's invoice and card payment look as if they did not exist.
  for (const [method, path] of [
    ["GET", `billing/invoices/${foreign}/document`],
    ["POST", `billing/invoices/${foreign}/card-payments`],
  ] as const) {
    expect((await send(parent, method, path)).status(), `${method} ${path}`).toBe(404);
  }
  const overdue: { family_id: string }[] = await (await send(parent, "GET", "billing/unpaid")).json();
  expect(overdue.filter((i) => i.family_id !== mine.familyId)).toEqual([]);
  for (const service of ["identity", "school", "billing", "messages"]) {
    expect((await send(parent, "GET", `${service}/internal/pending`)).status(), `${service} internal`).toBe(404);
  }
  const seen = await (await send(parent, "GET", `school/lessons?first=${isoDay(0)}&last=${isoDay(60)}`)).text();
  expect(seen).not.toContain(theirs.id);

  await signIn(page, teacherEmail, PASSWORD);
  await refusals(page, "teacher");
  const marks = { marks: [{ participant_id: lesson.students[0].participant_id, mark: "attended" }] };
  expect([403, 404]).toContain((await send(page, "PUT", `school/lessons/${lesson.id}/marks`, marks)).status());
  const own = await (await send(page, "GET", `school/lessons?first=${isoDay(0)}&last=${isoDay(60)}`)).json();
  expect(own).toEqual([]);
});
