import { Suspense } from "react";
import Workspace from "../workspace";

export default function SettingsPage() {
  return (
    <Suspense>
      <Workspace section="settings" />
    </Suspense>
  );
}
