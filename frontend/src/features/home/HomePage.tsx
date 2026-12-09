// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { useAvailability } from "../../lib/feature";
import { PageLayout } from "../../lib/ui";
import { useToday } from "./api";
import { CoachCard } from "./CoachCard";
import { TodayCard } from "./TodayCard";
import { WeekCard } from "./WeekCard";
import { WeightCard } from "./WeightCard";

/**
 * Start page "Was steht an?": what to do now and whether the progress is right. Cards in this order: "Heute dran",
 * "Gewichtstrend", "Konstanz der Woche", "Trainer-Fazit". Cards and parts of switched-off modules are hidden;
 * details and histories live in the statistics.
 */
export default function HomePage() {
  const { t } = useTranslation("home");
  const available = useAvailability();
  const today = useToday().data;
  const training = available(["training"]);
  const nutrition = available(["nutrition"]);
  const coach = available(["coach"]);
  const body = available(["body"]);

  return (
    <PageLayout title={t("title")}>
      <div className="mx-auto flex max-w-content flex-col gap-4 px-4 py-6">
        <h2 className="text-center text-xl text-fg">{t("greeting")}</h2>
        {today !== undefined && (training || nutrition) ? (
          <TodayCard today={today} training={training} nutrition={nutrition} coach={coach} />
        ) : null}
        {today !== undefined && body ? <WeightCard today={today} /> : null}
        {training || nutrition ? <WeekCard /> : null}
        {coach || body ? <CoachCard coach={coach} body={body} /> : null}
      </div>
    </PageLayout>
  );
}
