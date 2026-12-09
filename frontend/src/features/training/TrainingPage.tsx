// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";

import { useAvailability } from "../../lib/feature";
import { Icon, PageLayout, Sheet, Spinner, useConfirm } from "../../lib/ui";
import {
  moveItem,
  useCreatePlan,
  useCreateRoutine,
  usePlanVolume,
  useDeletePlan,
  usePlans,
  useReorderRoutines,
  useUpdatePlan,
  type Plan,
  type Workout,
} from "./api";
import { IconButton } from "./IconButton";
import { NameForm } from "./NameForm";
import { PlanSheet } from "./PlanSheet";
import { STATS_PATH } from "./StatsRedirect";
import { isRunning, useWorkoutLauncher, type LaunchTarget } from "./useWorkoutLauncher";
import { VolumePanel } from "./VolumePanel";
import { WorkoutHistory } from "./WorkoutHistory";

/**
 * Training: the active plan with its routines. Tapping a routine starts (or continues) its workout, the pencil
 * opens the routine editor, tapping the plan name switches or creates plans.
 */
export default function TrainingPage() {
  const { t } = useTranslation("training");
  const plans = usePlans();
  const [switching, setSwitching] = useState(false);
  const launcher = useWorkoutLauncher();
  const available = useAvailability();
  const all = plans.data ?? [];
  const active = all.find((plan) => plan.active) ?? null;
  const open = launcher.open;
  const openShown = open !== null && (active?.routines.some((routine) => routine.id === open.routineId) ?? false);

  function openPlans() {
    setSwitching(true);
  }

  return (
    <PageLayout
      title={t("title")}
      actions={
        available(["insights"]) ? (
          <Link
            to={STATS_PATH}
            className="flex h-9 items-center gap-1 rounded-lg px-2 text-xs text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="trending-up" size={16} />
            {t("stats.link")}
          </Link>
        ) : null
      }
    >
      <div className="mx-auto flex max-w-content flex-col gap-6 px-4 py-6">
        {plans.isPending ? <Spinner label={t("common:loading")} /> : null}
        {open !== null && !openShown ? (
          <Link
            to={`/training/workout/${open.id}`}
            className="flex min-h-12 items-center justify-center gap-2 rounded-2xl bg-accent px-4 text-on-accent"
          >
            <Icon name="play" size={18} />
            {t("start.continue", { name: open.name })}
          </Link>
        ) : null}
        {plans.isSuccess && all.length === 0 ? <EmptyState /> : null}
        {all.length > 0 && active === null ? (
          <button
            type="button"
            aria-haspopup="dialog"
            onClick={openPlans}
            className="flex min-h-11 items-center gap-1 self-start rounded-lg text-left text-sm text-fg-muted hover:text-fg"
          >
            {t("plan.none")}
            <Icon name="chevron-down" size={16} />
          </button>
        ) : null}
        {active === null ? null : (
          <PlanView plan={active} onOpenPlans={openPlans} launch={launcher.launch} open={open} />
        )}
        <WorkoutHistory />
      </div>
      {switching ? (
        <PlanSheet
          plans={all}
          onClose={() => {
            setSwitching(false);
          }}
        />
      ) : null}
      {launcher.sheet}
    </PageLayout>
  );
}

function EmptyState() {
  const { t } = useTranslation("training");
  const create = useCreatePlan();
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-line p-4">
      <h2 className="text-base text-fg">{t("empty.title")}</h2>
      <p className="text-sm text-fg-muted">{t("empty.text")}</p>
      <NameForm
        label={t("plan.nameLabel")}
        placeholder={t("plan.namePlaceholder")}
        submitLabel={t("plan.create")}
        pending={create.isPending}
        onSubmit={(name) => {
          create.mutate({ name, active: true });
        }}
      />
    </section>
  );
}

interface PlanViewProps {
  readonly plan: Plan;
  readonly onOpenPlans: () => void;
  readonly launch: (target: LaunchTarget) => void;
  readonly open: Workout | null;
}

function PlanView({ plan, onOpenPlans, launch, open }: PlanViewProps) {
  const { t } = useTranslation("training");
  const [renaming, setRenaming] = useState(false);
  const update = useUpdatePlan();
  const removePlan = useDeletePlan();
  const createRoutine = useCreateRoutine();
  const [adding, setAdding] = useState(false);
  const { confirm, dialog } = useConfirm();

  async function deletePlan() {
    const ok = await confirm({
      message: t("plan.deleteConfirm", { name: plan.name }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      removePlan.mutate(plan.id);
    }
  }

  return (
    <>
      <section className="flex flex-col gap-1">
        <p className="text-xs text-fg-muted">{t("plan.label")}</p>
        {renaming ? (
          <NameForm
            label={t("plan.nameLabel")}
            submitLabel={t("common:save")}
            initialValue={plan.name}
            autoFocus
            onSubmit={(name) => {
              update.mutate({ planId: plan.id, name });
              setRenaming(false);
            }}
            onCancel={() => {
              setRenaming(false);
            }}
            cancelLabel={t("common:cancel")}
          />
        ) : (
          <div className="flex items-center gap-1">
            <h2 className="flex min-w-0 flex-1">
              <button
                type="button"
                aria-haspopup="dialog"
                title={t("plan.switch")}
                onClick={onOpenPlans}
                className="flex min-h-11 min-w-0 items-center gap-1 rounded-lg text-left text-2xl text-fg hover:text-accent"
              >
                <span className="truncate">{plan.name}</span>
                <Icon name="chevron-down" size={20} className="shrink-0 text-fg-muted" />
              </button>
            </h2>
            <IconButton
              icon="pen-line"
              label={t("plan.rename")}
              onClick={() => {
                setRenaming(true);
              }}
            />
            <IconButton
              icon="trash"
              danger
              label={t("plan.delete", { name: plan.name })}
              onClick={() => {
                void deletePlan();
              }}
            />
            <IconButton
              icon="plus"
              label={t("routine.add")}
              onClick={() => {
                setAdding(true);
              }}
            />
          </div>
        )}
      </section>

      <RoutineList plan={plan} launch={launch} open={open} />
      <PlanVolume planId={plan.id} />

      {adding ? (
        <Sheet
          title={t("routine.add")}
          onClose={() => {
            setAdding(false);
          }}
        >
          <NameForm
            label={t("routine.nameLabel")}
            placeholder={t("routine.namePlaceholder")}
            submitLabel={t("common:add")}
            autoFocus
            pending={createRoutine.isPending}
            onSubmit={(name) => {
              createRoutine.mutate(
                { planId: plan.id, name },
                {
                  onSuccess: () => {
                    setAdding(false);
                  },
                },
              );
            }}
          />
        </Sheet>
      ) : null}
      {dialog}
    </>
  );
}

function PlanVolume({ planId }: { readonly planId: string }) {
  const volume = usePlanVolume(planId);
  return volume.data === undefined || volume.data === null ? null : (
    <VolumePanel volume={volume.data} id="plan-volume" />
  );
}

function RoutineList({
  plan,
  launch,
  open,
}: {
  readonly plan: Plan;
  readonly launch: (target: LaunchTarget) => void;
  readonly open: Workout | null;
}) {
  const { t } = useTranslation("training");
  const navigate = useNavigate();
  const reorder = useReorderRoutines();
  const ids = plan.routines.map((routine) => routine.id);

  function move(index: number, direction: -1 | 1) {
    const next = moveItem(ids, index, direction);
    if (next !== null) {
      reorder.mutate({ planId: plan.id, ids: next });
    }
  }

  return (
    <section className="flex flex-col gap-2">
      <h3 id="routines-heading" className="text-xs text-fg-muted">
        {t("routine.title")}
      </h3>
      {plan.routines.length === 0 ? <p className="text-sm text-fg-muted">{t("routine.none")}</p> : null}
      <ul aria-labelledby="routines-heading" className="flex flex-col gap-2">
        {plan.routines.map((routine, index) => {
          const target: LaunchTarget = { routineId: routine.id, name: routine.name };
          const running = isRunning(open, target);
          return (
            <li key={routine.id} className="flex items-center gap-1 rounded-xl border border-line bg-panel pr-1">
              <button
                type="button"
                aria-label={
                  running ? t("start.continue", { name: routine.name }) : t("start.next", { name: routine.name })
                }
                onClick={() => {
                  launch(target);
                }}
                className="flex min-h-14 min-w-0 flex-1 flex-col justify-center gap-0.5 rounded-l-xl px-4 text-left hover:bg-accent-hover"
              >
                <span className="flex items-center gap-2">
                  <span className="truncate text-fg">{routine.name}</span>
                  {running ? (
                    <span className="flex items-center gap-1 rounded-full border border-accent px-2 py-0.5 text-[10px] text-accent">
                      <Icon name="play" size={10} />
                      {t("routine.running")}
                    </span>
                  ) : null}
                  {plan.nextRoutineId === routine.id ? (
                    <span className="rounded-full bg-accent px-2 py-0.5 text-[10px] text-on-accent">
                      {t("routine.next")}
                    </span>
                  ) : null}
                </span>
                <span className="truncate text-xs text-fg-muted">
                  {routine.exercises.length === 0
                    ? t("routine.exercises", { count: 0 })
                    : routine.exercises.map((item) => item.exerciseName).join(" · ")}
                </span>
              </button>
              <IconButton
                icon="chevron-up"
                label={t("routine.moveUp", { name: routine.name })}
                disabled={index === 0}
                onClick={() => {
                  move(index, -1);
                }}
              />
              <IconButton
                icon="chevron-down"
                label={t("routine.moveDown", { name: routine.name })}
                disabled={index === plan.routines.length - 1}
                onClick={() => {
                  move(index, 1);
                }}
              />
              <IconButton
                icon="pen-line"
                label={t("routine.edit", { name: routine.name })}
                onClick={() => {
                  void navigate(`/training/routine/${routine.id}`);
                }}
              />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
