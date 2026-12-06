\set ON_ERROR_STOP on
BEGIN;

GRANT USAGE ON SCHEMA public TO :"research_operator";
GRANT SELECT (id, email, is_superuser), INSERT, UPDATE (is_active)
    ON TABLE public."user" TO :"research_operator";
GRANT SELECT, INSERT, UPDATE (invitation_digest, invitation_expires_at)
    ON TABLE public.researchaccount TO :"research_operator";
GRANT SELECT (user_id), DELETE
    ON TABLE public.researchsession TO :"research_operator";
GRANT INSERT ON TABLE public.researchaccountevent TO :"research_operator";

COMMIT;
