// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Shared UI building blocks (design tokens applied): icons, logo, buttons, page frames, charts.
 *
 * @packageDocumentation
 */
export { Button, type ButtonProps, type ButtonVariant } from "./Button";
export * from "./charts";
export { ConfirmDialog, type ConfirmDialogProps, type ConfirmRequest } from "./ConfirmDialog";
export { Icon, type IconProps } from "./Icon";
export { ICONS, isIconName, type IconName } from "./icons";
export { Logo, type LogoProps } from "./Logo";
export {
  MuscleVolumeList,
  type MuscleVolumeItem,
  type MuscleVolumeListProps,
  type VolumeRating,
} from "./MuscleVolumeList";
export { NumberStepper, type NumberStepperProps } from "./NumberStepper";
export { PageHeader, type PageHeaderProps } from "./PageHeader";
export { PageLayout, type PageLayoutProps } from "./PageLayout";
export { PagePlaceholder, type PagePlaceholderProps } from "./PagePlaceholder";
export { ProgressBar, type ProgressBarProps } from "./ProgressBar";
export { Sheet, type SheetProps } from "./Sheet";
export { Spinner, type SpinnerProps } from "./Spinner";
export { Tabs, type TabItem, type TabsProps } from "./Tabs";
export { useConfirm } from "./useConfirm";
