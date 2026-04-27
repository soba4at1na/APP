from pydantic import BaseModel, Field


class LoginPayload(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)


class ProfilePayload(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    bio: str = Field(default="", max_length=300)


class UserCreatePayload(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(employee|admin)$")
    position: str = Field(default="", max_length=120)
    department: str = Field(default="", max_length=120)
    hire_date: str | None = Field(default=None, max_length=10)
    hire_position: str | None = Field(default=None, max_length=120)
    org_unit_id: int | None = None


class UserUpdatePayload(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: str | None = Field(default=None, pattern="^(employee|admin)$")
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    position: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    org_unit_id: int | None = None
    bio: str | None = Field(default=None, max_length=300)
    hire_date: str | None = Field(default=None, max_length=10)
    hire_position: str | None = Field(default=None, max_length=120)
    force_password_change: bool | None = None


class WallPostPayload(BaseModel):
    title: str = Field(default="", max_length=150)
    text: str = Field(min_length=3, max_length=4000)
    is_published: bool = True


class WallCommentPayload(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class WallModerationPayload(BaseModel):
    action: str = Field(pattern="^(hide|unhide|delete)$")
    comment: str = Field(min_length=3, max_length=500)


class TaskCreatePayload(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=5, max_length=2000)
    assigned_to: int
    acceptor_user_id: int | None = None
    priority: str = Field(pattern="^(low|medium|high)$")
    estimate_hours: float | None = Field(default=None, ge=0, le=500)
    due_date: str | None = None


class TaskUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    priority: str | None = Field(default=None, pattern="^(low|medium|high)$")
    status: str | None = Field(default=None, pattern="^(new|in_progress|pending_review|done|archived|rework|overdue)$")
    assigned_to: int | None = None
    acceptor_user_id: int | None = None
    due_date: str | None = None
    estimate_hours: float | None = Field(default=None, ge=0, le=500)
    spent_hours: float | None = Field(default=None, ge=0, le=500)
    review_comment: str | None = Field(default=None, max_length=1000)
    executor_comment: str | None = Field(default=None, max_length=1000)
    executor_artifact_url: str | None = Field(default=None, max_length=600)
    executor_artifact_title: str | None = Field(default=None, max_length=160)


class TaskReviewPayload(BaseModel):
    approve: bool
    comment: str | None = Field(default=None, max_length=1000)


class TaskWorklogCreatePayload(BaseModel):
    hours: float = Field(gt=0, le=24)
    comment: str = Field(min_length=3, max_length=1000)
    artifact_url: str | None = Field(default=None, max_length=600)
    artifact_title: str | None = Field(default=None, max_length=160)


class TaskRequestCreatePayload(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=5, max_length=2000)
    target_user_id: int
    priority: str = Field(pattern="^(low|medium|high)$")
    estimate_hours: float | None = Field(default=None, ge=0, le=500)
    due_date: str | None = None


class TaskRequestDecisionPayload(BaseModel):
    approve: bool
    comment: str | None = Field(default=None, max_length=1000)


class TaskRequestUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    target_user_id: int | None = None
    priority: str | None = Field(default=None, pattern="^(low|medium|high)$")
    estimate_hours: float | None = Field(default=None, ge=0, le=500)
    due_date: str | None = None


class TaskTemplateCreatePayload(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=5, max_length=2000)
    assigned_to: int
    priority: str = Field(pattern="^(low|medium|high)$")
    schedule_type: str = Field(pattern="^(weekly|monthly)$")
    weekday: int | None = Field(default=None, ge=0, le=6)
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    due_hour: int = Field(default=12, ge=0, le=23)
    is_active: bool = True


class TaskTemplateUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    assigned_to: int | None = None
    priority: str | None = Field(default=None, pattern="^(low|medium|high)$")
    schedule_type: str | None = Field(default=None, pattern="^(weekly|monthly)$")
    weekday: int | None = Field(default=None, ge=0, le=6)
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    due_hour: int | None = Field(default=None, ge=0, le=23)
    is_active: bool | None = None


class NotificationsReadPayload(BaseModel):
    ids: list[int] | None = None


class OrgUnitHeadAssignPayload(BaseModel):
    new_head_user_id: int
    previous_head_position: str | None = Field(default=None, max_length=120)


class DocumentPayload(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=500)
    url: str = Field(min_length=5, max_length=600)


class OptionNamePayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class PasswordChangePayload(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)
    confirm_new_password: str = Field(min_length=1, max_length=128)


class ForcePasswordChangePayload(BaseModel):
    new_password: str = Field(min_length=1, max_length=128)
    confirm_new_password: str = Field(min_length=1, max_length=128)


class SecuritySettingsPayload(BaseModel):
    password_min_length: int | None = Field(default=None, ge=6, le=64)
    password_require_upper: bool | None = None
    password_require_digit: bool | None = None
    session_hours: int | None = Field(default=None, ge=1, le=168)
    failed_limit: int | None = Field(default=None, ge=2, le=20)
    block_minutes: int | None = Field(default=None, ge=1, le=1440)
    login_window_start_hour: int | None = Field(default=None, ge=0, le=23)
    login_window_end_hour: int | None = Field(default=None, ge=0, le=23)
    single_session_per_user: bool | None = None
    monitor_enforce_mode: bool | None = None
    dlp_warn_score: int | None = Field(default=None, ge=1, le=100)
    dlp_block_score: int | None = Field(default=None, ge=1, le=100)
    force_password_change_all: bool | None = None


class SecurityFeedUpdatePayload(BaseModel):
    include_remote: bool = True


class SecurityBduImportPayload(BaseModel):
    payload_json: str = Field(min_length=2, max_length=2000000)


class SecurityFeedPreviewQuery(BaseModel):
    source: str = Field(min_length=2, max_length=40)
    limit: int = Field(default=30, ge=1, le=200)


class GoalCreatePayload(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=1200)
    owner_user_id: int | None = None
    department: str | None = Field(default=None, max_length=120)
    target_value: int | None = Field(default=None, ge=0, le=1000000)
    current_value: int | None = Field(default=None, ge=0, le=1000000)
    period_start: str | None = None
    period_end: str | None = None
    status: str | None = Field(default=None, pattern="^(active|completed|on_hold)$")


class GoalUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=1200)
    owner_user_id: int | None = None
    department: str | None = Field(default=None, max_length=120)
    target_value: int | None = Field(default=None, ge=0, le=1000000)
    current_value: int | None = Field(default=None, ge=0, le=1000000)
    period_start: str | None = None
    period_end: str | None = None
    status: str | None = Field(default=None, pattern="^(active|completed|on_hold)$")


class GoalTaskLinkPayload(BaseModel):
    task_id: int


class TaskRiskCreatePayload(BaseModel):
    task_id: int
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=1200)
    probability: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)
    owner_user_id: int | None = None
    response_deadline: str | None = None
    status: str | None = Field(default=None, pattern="^(open|mitigated|accepted|closed)$")


class TaskRiskUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=1200)
    probability: int | None = Field(default=None, ge=1, le=5)
    impact: int | None = Field(default=None, ge=1, le=5)
    owner_user_id: int | None = None
    response_deadline: str | None = None
    status: str | None = Field(default=None, pattern="^(open|mitigated|accepted|closed)$")
