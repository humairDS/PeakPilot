import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { FiDownload, FiMenu, FiX } from "react-icons/fi";
import { canInstall, promptInstall, subscribeInstall } from "../../services/pwa";

function Sidebar({ profile }) {
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false); // phone menu
  const [installable, setInstallable] = useState(canInstall);

  useEffect(() => subscribeInstall(() => setInstallable(canInstall())), []);

  // Stop the page behind the open phone menu from scrolling.
  useEffect(() => {
    document.body.style.overflow = menuOpen ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [menuOpen]);

  const handleLogout = () => {
    localStorage.removeItem("token");
    navigate("/login");
  };

  const closeMenu = () => setMenuOpen(false);

  const navLinkClass = ({ isActive }) => (isActive ? "nav-item active" : "nav-item");

  return (
    <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
      <div>
        <div className="sidebar-brand">
          <img className="sidebar-brand-logo" src="/favicon.svg" alt="" width="48" height="48" />
          <div className="sidebar-brand-text">
            <h2>PeakPilot</h2>
            <span>Fitness Command Center</span>
          </div>

          <button
            type="button"
            className="sidebar-menu-toggle"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <FiX /> : <FiMenu />}
          </button>
        </div>

        <nav className="sidebar-nav" onClick={closeMenu}>
          <div className="nav-group">
            <p className="nav-group-title">Overview</p>
            <NavLink to="/" end className={navLinkClass}>
              Dashboard
            </NavLink>
          </div>

          <div className="nav-group">
            <p className="nav-group-title">Nutrition</p>
            <NavLink to="/meal" className={navLinkClass}>
              Meal Plan
            </NavLink>
            <NavLink to="/diet-check" className={navLinkClass}>
              Diet Check
            </NavLink>
          </div>

          <div className="nav-group">
            <p className="nav-group-title">Training</p>
            <NavLink to="/workout" className={navLinkClass}>
              Workout Plan
            </NavLink>
            <NavLink to="/progress" className={navLinkClass}>
              Progress
            </NavLink>
          </div>

          <div className="nav-group">
            <p className="nav-group-title">AI Insights</p>
            <NavLink to="/model-performance" className={navLinkClass}>
              Model Performance
            </NavLink>
          </div>

          <div className="nav-group">
            <p className="nav-group-title">Account</p>
            <NavLink to="/profile" className={navLinkClass}>
              Profile
            </NavLink>
          </div>
        </nav>
      </div>

      <div className="sidebar-footer">
        {installable && (
          <button type="button" className="install-btn" onClick={promptInstall}>
            <FiDownload /> Install app
          </button>
        )}

        <div className="sidebar-user-card">
          <div className="avatar">{(profile?.first_name?.[0] || "U").toUpperCase()}</div>

          <div className="sidebar-user-info">
            <p>{profile?.first_name || "User"}</p>
            <span>{profile?.goal || "Fitness Goal"}</span>
          </div>
        </div>

        <button className="logout-btn" onClick={handleLogout}>
          Logout
        </button>
      </div>
    </aside>
  );
}

export default Sidebar;
