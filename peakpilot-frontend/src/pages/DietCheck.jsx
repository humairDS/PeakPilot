import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import Layout from "../components/layout/Layout";
import { errorMessage } from "../services/api";
import { getDashboard } from "../services/dashboard";
import { getDietCheck, regenerateMealPlan } from "../services/meal";

const VERDICT_BADGE = {
  on_track: "badge-success",
  too_slow: "badge-warning",
  too_fast: "badge-warning",
  drifting: "badge-warning",
  wrong_direction: "badge-danger",
};

const signed = (value, unit) =>
  value === null || value === undefined ? "--" : `${value > 0 ? "+" : ""}${value} ${unit}`;

function ProgressBar({ value, max }) {
  const pct = max ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return (
    <div className="metric-progress">
      <div className="metric-progress-track">
        <div className="metric-progress-fill" style={{ "--progress": `${pct}%` }} />
      </div>
    </div>
  );
}

function WeightChart({ series }) {
  return (
    <div style={{ width: "100%", height: 320 }}>
      <ResponsiveContainer>
        <LineChart data={series} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
          <XAxis dataKey="date" stroke="#7f90b0" tick={{ fontSize: 12 }} />
          <YAxis
            stroke="#7f90b0"
            tick={{ fontSize: 12 }}
            domain={["dataMin - 0.5", "dataMax + 0.5"]}
            tickFormatter={(v) => v.toFixed(1)}
            unit=" kg"
            width={70}
          />
          <Tooltip
            contentStyle={{
              background: "#0c1728",
              border: "1px solid rgba(255,255,255,0.12)",
              borderRadius: 12,
            }}
            formatter={(value) => `${Number(value).toFixed(1)} kg`}
          />
          <Legend />
          <Line
            type="monotone"
            dataKey="weight"
            name="Logged weight"
            stroke="#64d2ff"
            strokeWidth={2}
            dot={{ r: 3 }}
          />
          <Line
            type="linear"
            dataKey="trend"
            name="Your trend"
            stroke="#22c55e"
            strokeWidth={3}
            dot={false}
          />
          <Line
            type="linear"
            dataKey="expected"
            name="Plan predicted"
            stroke="#8b5cf6"
            strokeDasharray="6 4"
            strokeWidth={2}
            dot={false}
          />
          <Line
            type="linear"
            dataKey="goal_path"
            name="Goal pace"
            stroke="#f59e0b"
            strokeDasharray="2 4"
            strokeWidth={2}
            dot={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function DietCheck() {
  const [profile, setProfile] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [applying, setApplying] = useState(false);
  const [statusMsg, setStatusMsg] = useState(null);

  const load = useCallback(async () => {
    try {
      const [dashboard, check] = await Promise.all([
        getDashboard().catch(() => null),
        getDietCheck(),
      ]);
      setProfile(dashboard?.profile || null);
      setResult(check);
    } catch (error) {
      setResult({ status: "error", message: errorMessage(error) });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const applyRecommendation = async () => {
    setStatusMsg(null);
    setApplying(true);
    try {
      const plan = await regenerateMealPlan();
      setStatusMsg({
        type: "success",
        text: `New meal plan created at ${plan.daily_calories} kcal/day. Open the Meal Plan page to see it.`,
      });
      await load();
    } catch (error) {
      setStatusMsg({ type: "error", text: errorMessage(error, "Failed to create the new meal plan.") });
    } finally {
      setApplying(false);
    }
  };

  const header = (
    <div className="page-header">
      <div className="page-title-block">
        <h1>Diet Check</h1>
        <p>
          How accurate has your meal plan been? PeakPilot compares your logged
          weight trend with what the plan predicted and tells you if it needs to change.
        </p>
      </div>
      <div className="page-actions">
        <button
          className="secondary-btn"
          onClick={() => {
            setLoading(true);
            load();
          }}
          disabled={loading}
        >
          Re-check
        </button>
      </div>
    </div>
  );

  if (loading) {
    return (
      <Layout profile={profile}>
        <div className="dashboard-loading">
          <div className="loading-card">
            <h2>Analysing your progress...</h2>
          </div>
        </div>
      </Layout>
    );
  }

  if (!result || result.status !== "ok") {
    const needsProfile = result?.status === "incomplete_profile";
    const needsData = result?.status === "insufficient_data";

    return (
      <Layout profile={profile}>
        {header}
        <div className="dashboard-card">
          <div className="dashboard-card-body">
            <h2 className="dashboard-card-title" style={{ marginBottom: 8 }}>
              {needsProfile ? "Profile needed" : needsData ? "Not enough data yet" : "Diet Check unavailable"}
            </h2>
            <p style={{ color: "var(--text-soft)", lineHeight: 1.7 }}>{result?.message}</p>

            {needsData && (
              <div className="insight-grid" style={{ marginTop: 16 }}>
                <div className="insight-tile">
                  <div className="insight-label">Weigh-ins on this plan</div>
                  <div className="insight-value">{result.entries_logged} / 3</div>
                  <ProgressBar value={result.entries_logged} max={3} />
                </div>
                <div className="insight-tile">
                  <div className="insight-label">Days covered</div>
                  <div className="insight-value">{result.days_covered} / 6</div>
                  <ProgressBar value={result.days_covered} max={6} />
                </div>
              </div>
            )}

            <div className="hero-actions" style={{ marginTop: 20 }}>
              <Link to={needsProfile ? "/profile" : "/progress"}>
                <button className="primary-btn">
                  {needsProfile ? "Complete profile" : "Log today's weight"}
                </button>
              </Link>
            </div>
          </div>
        </div>
      </Layout>
    );
  }

  const { adherence = {}, flags = [] } = result;
  const canApply = result.calorie_adjustment !== 0;

  return (
    <Layout profile={profile}>
      {header}

      {statusMsg && <div className={`inline-alert ${statusMsg.type}`}>{statusMsg.text}</div>}

      <div className="coach-card" style={{ marginBottom: 24 }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
          <h3 style={{ fontSize: "1.4rem" }}>{result.verdict_label}</h3>
          <span className={`badge ${VERDICT_BADGE[result.verdict] || "badge-brand"}`}>
            {result.window.days} days · {result.window.entries} weigh-ins
          </span>
        </div>
        <p style={{ margin: "10px 0 0", lineHeight: 1.7 }}>{result.summary}</p>
        <p style={{ margin: "10px 0 0", fontWeight: 800, fontSize: "1.05rem" }}>{result.advice}</p>

        {canApply && (
          <div className="hero-actions" style={{ marginTop: 16 }}>
            <button className="primary-btn" onClick={applyRecommendation} disabled={applying}>
              {applying
                ? "Creating new meal plan..."
                : `Apply: new meal plan at ${result.recommended_calories} kcal`}
            </button>
          </div>
        )}
      </div>

      <section className="metrics-grid">
        <div className="metric-card">
          <div className="metric-top">
            <div className="metric-label">Plan accuracy</div>
            <div className="metric-icon">🎯</div>
          </div>
          <div className="metric-value">{result.prediction_accuracy}%</div>
          <div className="metric-foot">
            How closely your real weight change matched the change the plan predicted.
          </div>
          <ProgressBar value={result.prediction_accuracy} max={100} />
        </div>

        <div className="metric-card success">
          <div className="metric-top">
            <div className="metric-label">Actual change</div>
            <div className="metric-icon">⚖️</div>
          </div>
          <div className="metric-value">{signed(result.actual_weekly_change, "kg/wk")}</div>
          <div className="metric-foot">
            Plan predicted {signed(result.expected_weekly_change, "kg/wk")}; goal pace is{" "}
            {signed(result.goal_weekly_change, "kg/wk")}.
          </div>
        </div>

        <div className="metric-card purple">
          <div className="metric-top">
            <div className="metric-label">Your real maintenance</div>
            <div className="metric-icon">🔥</div>
          </div>
          <div className="metric-value">{result.measured_tdee} kcal</div>
          <div className="metric-foot">
            Measured from your data. The formula estimate was {result.formula_tdee} kcal.
          </div>
        </div>

        <div className="metric-card warning">
          <div className="metric-top">
            <div className="metric-label">Recommended intake</div>
            <div className="metric-icon">🍽️</div>
          </div>
          <div className="metric-value">{result.recommended_calories} kcal</div>
          <div className="metric-foot">
            Currently {result.intake_calories} kcal
            {result.intake_source === "estimated" ? " (estimated)" : " (from your meal plan)"} ·{" "}
            {signed(result.calorie_adjustment, "kcal")}
          </div>
        </div>
      </section>

      <section className="dashboard-main-grid" style={{ marginTop: 24 }}>
        <div className="dashboard-section">
          <div className="dashboard-card">
            <div className="dashboard-card-head">
              <div>
                <h2 className="dashboard-card-title">Weight trend vs plan</h2>
                <p className="dashboard-card-subtitle">
                  {result.window.start} to {result.window.end}. The green trend line smooths
                  out daily water-weight swings.
                </p>
              </div>
            </div>
            <div className="dashboard-card-body">
              <WeightChart series={result.series} />
            </div>
          </div>

          <div className="dashboard-card">
            <div className="dashboard-card-head">
              <div>
                <h2 className="dashboard-card-title">How this is calculated</h2>
                <p className="dashboard-card-subtitle">The method behind the verdict.</p>
              </div>
            </div>
            <div className="dashboard-card-body" style={{ color: "var(--text-soft)", lineHeight: 1.7 }}>
              <ol style={{ margin: 0, paddingLeft: 20 }}>
                <li>
                  A least-squares line is fitted through every weigh-in since your current meal
                  plan started, giving your real rate of change in kg per week.
                </li>
                <li>
                  Your plan's predicted change is (plan calories − formula maintenance) × 7 ÷ 7700,
                  since about 7700 kcal equals 1 kg of body weight. Maintenance uses the
                  Mifflin-St Jeor equation.
                </li>
                <li>
                  Plan accuracy = 100% − 100% per 1 kg/week of difference between predicted and
                  real change.
                </li>
                <li>
                  Real maintenance = plan calories − (real change × 7700 ÷ 7). The new target adds
                  your goal pace on top of that, changing calories by at most 500 kcal at a time.
                </li>
              </ol>
            </div>
          </div>
        </div>

        <div className="dashboard-section">
          <div className="dashboard-card">
            <div className="dashboard-card-head">
              <div>
                <h2 className="dashboard-card-title">Adherence</h2>
                <p className="dashboard-card-subtitle">What happened during this period.</p>
              </div>
            </div>
            <div className="dashboard-card-body">
              <div className="insight-grid">
                <div className="insight-tile">
                  <div className="insight-label">Followed meal plan</div>
                  <div className="insight-value">
                    {adherence.diet_followed_pct != null ? `${adherence.diet_followed_pct}%` : "--"}
                  </div>
                  <div className="insight-note">Of the days you answered.</div>
                </div>
                <div className="insight-tile">
                  <div className="insight-label">Workouts</div>
                  <div className="insight-value">
                    {adherence.workouts_completed} / {adherence.workouts_planned || "--"}
                  </div>
                  <div className="insight-note">Logged vs planned.</div>
                </div>
                <div className="insight-tile">
                  <div className="insight-label">Avg sleep</div>
                  <div className="insight-value">
                    {adherence.avg_sleep != null ? `${adherence.avg_sleep} h` : "--"}
                  </div>
                </div>
                <div className="insight-tile">
                  <div className="insight-label">Avg water</div>
                  <div className="insight-value">
                    {adherence.avg_water != null ? `${adherence.avg_water} L` : "--"}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="dashboard-card">
            <div className="dashboard-card-head">
              <div>
                <h2 className="dashboard-card-title">Things to watch</h2>
                <p className="dashboard-card-subtitle">Observations from your logs.</p>
              </div>
            </div>
            <div className="dashboard-card-body">
              {flags.length === 0 ? (
                <p style={{ color: "var(--text-soft)", margin: 0 }}>
                  Nothing unusual. Sleep, hydration and consistency look good.
                </p>
              ) : (
                <div className="list-stack">
                  {flags.map((flag, index) => (
                    <div
                      key={index}
                      className={`inline-alert ${flag.level === "warning" ? "warning" : "info"}`}
                      style={{ marginBottom: 0 }}
                    >
                      {flag.text}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </section>
    </Layout>
  );
}

export default DietCheck;
