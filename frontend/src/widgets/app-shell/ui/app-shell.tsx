import { Outlet } from 'react-router-dom';
import { Sidebar } from './sidebar';

export function AppShell() {
  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground md:flex-row">
      <Sidebar />
      <main className="flex min-w-0 flex-1 flex-col gap-6 px-4 pb-12 pt-7 md:px-9">
        <Outlet />
      </main>
    </div>
  );
}
