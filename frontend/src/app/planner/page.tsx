import FilterBar from "@/components/planner/FilterBar";
import KpiStrip from "@/components/planner/KpiStrip";
import RiskHeatmap from "@/components/planner/RiskHeatmap";
import FlightTable from "@/components/planner/FlightTable";
import WhatIfSimulator from "@/components/planner/WhatIfSimulator";

export default function PlannerPage() {
  return (
    <main className="flex flex-col gap-6 p-6">
      <FilterBar />
      <KpiStrip />
      <RiskHeatmap />
      <FlightTable />
      <WhatIfSimulator />
    </main>
  );
}
