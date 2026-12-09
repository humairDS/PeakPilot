import { NavLink } from "react-router-dom";
import { FiActivity, FiCoffee, FiHome, FiTarget, FiTrendingUp } from "react-icons/fi";

// Bottom navigation shown only on phones (see .mobile-tabbar in App.css).
const TABS = [
  { to: "/", label: "Home", icon: FiHome, end: true },
  { to: "/meal", label: "Meals", icon: FiCoffee },
  { to: "/diet-check", label: "Diet Check", icon: FiTarget },
  { to: "/workout", label: "Workout", icon: FiActivity },
  { to: "/progress", label: "Progress", icon: FiTrendingUp },
];

function MobileTabBar() {
  return (
    <nav className="mobile-tabbar" aria-label="Main">
      {TABS.map((tab) => {
        const Icon = tab.icon;
        return (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) => `mobile-tab ${isActive ? "active" : ""}`}
          >
            <Icon aria-hidden="true" />
            <span>{tab.label}</span>
          </NavLink>
        );
      })}
    </nav>
  );
}

export default MobileTabBar;
