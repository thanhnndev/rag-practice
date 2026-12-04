"""Tests for audit log error handling and edge cases.

Verifies that audit log write failures include structured error details
and that the system degrades gracefully when the audit database is unavailable.
"""
import io
import sys
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

import pytest

from src.core.audit import write_audit_log
from src.db.models import AuditLog


class TestAuditLogErrorDetails:
    """Verify that audit log write failures include exception details."""

    def test_write_audit_log_includes_error_on_db_failure(self):
        """When the database is unreachable, the error log includes exception details.

        The structlog logger writes to stdout, so we capture that output.
        """
        mock_stdout = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = mock_stdout

        try:
            with patch("src.core.audit.SessionLocal") as mock_session_local:
                mock_session = MagicMock()
                mock_session_local.return_value = mock_session
                mock_session.commit.side_effect = ConnectionError(
                    "Could not connect to database"
                )

                write_audit_log(
                    user_id="test-user",
                    request_id="test-req-id",
                    method="POST",
                    path="/api/sessions",
                    status_code=201,
                    duration_ms=10.0,
                    ip="127.0.0.1",
                )

                # Verify rollback was called
                mock_session.rollback.assert_called_once()
                mock_session.close.assert_called_once()

                # Verify error log includes exception details in stdout
                output = mock_stdout.getvalue()
                assert "audit_log_write_failed" in output
                assert "Could not connect to database" in output
                assert "ConnectionError" in output
        finally:
            sys.stdout = original_stdout

    def test_write_audit_log_includes_error_type(self):
        """Error log should include the exception type name."""
        mock_stdout = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = mock_stdout

        try:
            with patch("src.core.audit.SessionLocal") as mock_session_local:
                mock_session = MagicMock()
                mock_session_local.return_value = mock_session
                mock_session.commit.side_effect = ValueError("invalid constraint")

                write_audit_log(
                    user_id=None,
                    request_id="req-type-test",
                    method="GET",
                    path="/api/health",
                    status_code=500,
                    duration_ms=5.0,
                )

                mock_session.rollback.assert_called_once()

                output = mock_stdout.getvalue()
                assert "ValueError" in output
        finally:
            sys.stdout = original_stdout

    def test_write_audit_log_success_does_not_error(self):
        """Successful audit log write should not produce error logs."""
        mock_stdout = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = mock_stdout

        try:
            with patch("src.core.audit.SessionLocal") as mock_session_local:
                mock_session = MagicMock()
                mock_session_local.return_value = mock_session

                write_audit_log(
                    user_id="user-123",
                    request_id="success-req",
                    method="GET",
                    path="/api/test",
                    status_code=200,
                    duration_ms=15.0,
                )

                mock_session.commit.assert_called_once()
                mock_session.rollback.assert_not_called()

                output = mock_stdout.getvalue()
                assert "audit_log_write_failed" not in output
        finally:
            sys.stdout = original_stdout


class TestAuditLogEdgeCases:
    """Edge cases for audit logging."""

    def test_write_audit_log_with_null_user_id(self):
        """Audit log should accept None for user_id (unauthenticated requests)."""
        with patch("src.core.audit.SessionLocal") as mock_session_local:
            mock_session = MagicMock()
            mock_session_local.return_value = mock_session

            write_audit_log(
                user_id=None,
                request_id="anon-req",
                method="POST",
                path="/api/auth/login",
                status_code=200,
                duration_ms=50.0,
                ip="10.0.0.1",
            )

            # Verify the entry was created with user_id=None
            added_entry = mock_session.add.call_args[0][0]
            assert added_entry.user_id is None
            assert added_entry.request_id == "anon-req"
            mock_session.commit.assert_called_once()

    def test_write_audit_log_rollback_on_any_exception(self):
        """Any exception during write should trigger rollback."""
        with patch("src.core.audit.SessionLocal") as mock_session_local:
            mock_session = MagicMock()
            mock_session_local.return_value = mock_session
            mock_session.add.side_effect = Exception("unexpected error")

            write_audit_log(
                user_id="user-1",
                request_id="fail-req",
                method="DELETE",
                path="/api/resource/42",
                status_code=204,
                duration_ms=5.0,
            )

            mock_session.rollback.assert_called_once()
            mock_session.close.assert_called_once()
