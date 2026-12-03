const collectorUrl = "https://api.goldwise.levanquang.com/internal/jobs/collect-market";
const forecastUrl = "https://api.goldwise.levanquang.com/internal/jobs/publish-forecast";
const shadowUrl = "https://api.goldwise.levanquang.com/internal/jobs/shadow-forecast";

async function runForecast(scheduledAt, env) {
  const utc = new Date(scheduledAt);
  const morning = utc.getUTCHours() === 2 && utc.getUTCMinutes() === 30;
  const shadow = utc.getUTCHours() === 13 && utc.getUTCMinutes() === 0;
  if ((!morning && !shadow) || !env.FORECAST_JOB_TOKEN) {
    return;
  }
  // The Cron timestamp can include seconds. The evening data cutoff is 20:00:00 Vietnam time.
  const forecastSlot = shadow ? utc.setUTCSeconds(0, 0) : scheduledAt;
  const response = await fetch(shadow ? shadowUrl : forecastUrl, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.FORECAST_JOB_TOKEN}`,
      "X-Forecast-Scheduled-At": String(forecastSlot),
    },
    redirect: "manual",
    signal: AbortSignal.timeout(180_000),
  });
  if (!response.ok) {
    await response.body?.cancel();
    throw new Error(`Forecast job returned HTTP ${response.status}`);
  }
  const { status } = await response.json();
  if (!["ok", "paused", "waiting_for_close", "skipped"].includes(status) && !(morning && status === "already_requested")) {
    throw new Error("Forecast job did not return a recognized outcome");
  }
  console.log(`forecast-cron scheduled_at_ms=${scheduledAt} stage=${shadow ? "shadow" : "updated"} status=${status}`);
}

export default {
  async scheduled(controller, env) {
    try {
      await collectMarket(controller, env);
    } finally {
      await runForecast(controller.scheduledTime, env);
    }
  },
};

async function collectMarket(controller, env) {
  const scheduledAt = controller.scheduledTime;
  console.log(`market-cron scheduled_at_ms=${scheduledAt} cron=${controller.cron} started`);

  if (!env.MARKET_CRON_TOKEN) {
    throw new Error("MARKET_CRON_TOKEN is missing");
  }

  const response = await fetch(collectorUrl, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.MARKET_CRON_TOKEN}`,
      "X-Market-Scheduled-At": String(scheduledAt),
    },
    redirect: "manual",
    signal: AbortSignal.timeout(180_000),
  });
  if (!response.ok) {
    await response.body?.cancel();
    throw new Error(`Market collector returned HTTP ${response.status}`);
  }
  const result = await response.json();
  if (result.status !== "ok") {
    throw new Error("Market collector did not confirm completion");
  }

  console.log(`market-cron scheduled_at_ms=${scheduledAt} completed`);
}
