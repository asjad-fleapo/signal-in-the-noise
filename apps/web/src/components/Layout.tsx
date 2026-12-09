import { NavLink, Outlet } from "react-router";

const NAV = [
  { to: "/", label: "Desk" },
  { to: "/company", label: "Company" },
  { to: "/feed", label: "Feed" },
  { to: "/portfolio", label: "Portfolio" },
  { to: "/shock", label: "Market Shock" },
];

export default function Layout() {
  return (
    <div className="min-h-screen">
      <nav className="flex gap-4 border-b px-6 py-3">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            className={({ isActive }) => (isActive ? "font-semibold underline" : "")}
          >
            {item.label}
          </NavLink>
        ))}
      </nav>
      <main className="p-6">
        <Outlet />
      </main>
      <footer className="px-6 py-3 text-xs text-gray-500">
        Educational paper-trading research only. Not investment advice.
      </footer>
    </div>
  );
}
