import Sidebar from "./Sidebar";
import MobileTabBar from "./MobileTabBar";

function Layout({ children, profile }) {
  return (
    <div className="app-shell">
      <Sidebar profile={profile} />

      <main className="app-main">
        <div className="app-content">{children}</div>
      </main>

      <MobileTabBar />
    </div>
  );
}

export default Layout;
