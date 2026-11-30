import { redirect } from "next/navigation";

// Roles are switched from the profile button in the sidebar; start on the planner view.
export default function Home() {
  redirect("/planner");
}
