CREATE TABLE bath_plans (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runs(id),
    label text NOT NULL CHECK (char_length(label) BETWEEN 3 AND 120),
    capacity_ml integer NOT NULL CHECK (capacity_ml > 0),
    tolerance_pct double precision NOT NULL CHECK (tolerance_pct >= 0 AND tolerance_pct <= 100),
    buffer_ml double precision NOT NULL CHECK (buffer_ml >= 0),
    members_total integer NOT NULL CHECK (members_total > 0),
    conforming_members integer NOT NULL CHECK (conforming_members >= 0),
    state text NOT NULL DEFAULT 'open' CHECK (state IN ('open','stopped')),
    stop_reason text CHECK (stop_reason IN ('no_conforming_members','capacity_exceeded')),
    planned_ml integer NOT NULL CHECK (planned_ml >= 0),
    target_ml integer NOT NULL CHECK (target_ml >= 0),
    mixed_ml integer NOT NULL DEFAULT 0 CHECK (mixed_ml >= 0),
    opened_at timestamptz,
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, label),
    CHECK (conforming_members <= members_total),
    CHECK (mixed_ml <= capacity_ml),
    CHECK ((state = 'stopped') = (stop_reason IS NOT NULL))
);
CREATE TABLE bath_screens (
    plan_id uuid NOT NULL REFERENCES bath_plans(id) ON DELETE CASCADE,
    screen_id text NOT NULL,
    estimate_ml double precision NOT NULL,
    member_strip_ml jsonb NOT NULL CHECK (jsonb_typeof(member_strip_ml) = 'array'),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','done','dropped')),
    actual_ml double precision CHECK (actual_ml >= 0),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (plan_id, screen_id),
    CHECK ((status = 'done') = (actual_ml IS NOT NULL))
);
CREATE TABLE bath_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_id uuid NOT NULL REFERENCES bath_plans(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('plan','actual','mix','stop')),
    amount_ml integer CHECK (amount_ml >= 0),
    request_key text CHECK (char_length(request_key) BETWEEN 1 AND 96),
    actor_id uuid REFERENCES users(id),
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX bath_plans_recent ON bath_plans (created_at DESC, id DESC);
CREATE INDEX bath_plans_run ON bath_plans (run_id, created_at DESC);
CREATE INDEX bath_events_plan ON bath_events (plan_id, id);
CREATE UNIQUE INDEX bath_events_request ON bath_events (plan_id, request_key) WHERE request_key IS NOT NULL;
