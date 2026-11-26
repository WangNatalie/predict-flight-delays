import Link from "next/link";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 p-8">
      <h1 className="text-3xl font-semibold">Delay Ahead</h1>
      <div className="flex gap-4">
        <Link href="/planner" className="rounded border px-4 py-2">
          Operations Planner
        </Link>
        <Link href="/gate" className="rounded border px-4 py-2">
          Gate Agent
        </Link>
      </div>
    </main>
  );
}
