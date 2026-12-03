import type { ReactNode } from "react";
import { Route, Routes } from "react-router";

import type { Role } from "./api/identity";
import { DirectorArea } from "./areas/director/DirectorArea";
import { FamilyArea } from "./areas/family/FamilyArea";
import { OfficeArea } from "./areas/office/OfficeArea";
import { ApplyPage } from "./areas/public/ApplyPage";
import { SignInLinkPage } from "./areas/public/SignInLinkPage";
import { SignInPage } from "./areas/public/SignInPage";
import { TeacherArea } from "./areas/teacher/TeacherArea";
import { RequireRole, Start } from "./auth/guards";
import { SessionProvider } from "./auth/session";
import { CzechOnly, LanguageProvider } from "./i18n";

function staff(roles: Role[], area: ReactNode) {
  return (
    <RequireRole roles={roles}>
      <CzechOnly>{area}</CzechOnly>
    </RequireRole>
  );
}

export function App() {
  return (
    <SessionProvider>
      <LanguageProvider>
        <Routes>
          <Route path="/apply" element={<ApplyPage />} />
          <Route path="/signin" element={<SignInPage />} />
          <Route path="/signin/link" element={<SignInLinkPage />} />
          <Route
            path="/family/*"
            element={
              <RequireRole roles={["parent"]}>
                <FamilyArea />
              </RequireRole>
            }
          />
          <Route path="/teacher/*" element={staff(["teacher"], <TeacherArea />)} />
          <Route path="/office/*" element={staff(["office", "director"], <OfficeArea />)} />
          <Route path="/director/*" element={staff(["director"], <DirectorArea />)} />
          <Route path="*" element={<Start />} />
        </Routes>
      </LanguageProvider>
    </SessionProvider>
  );
}
