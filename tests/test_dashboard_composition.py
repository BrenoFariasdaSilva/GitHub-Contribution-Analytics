"""Test dashboard composition behavior."""

from contribution_analytics.dashboards import DASHBOARDS
from contribution_analytics.research import SPECS


def test_dashboard_metric_keys_exist_and_are_unique():
    """Verify dashboard metric keys exist and are unique."""
    known = {spec.key for spec in SPECS}
    for dashboard in DASHBOARDS.values():
        assert dashboard.description
        assert dashboard.metrics
        assert set(dashboard.metrics) <= known
        assert len(set(dashboard.metrics)) == len(dashboard.metrics)


def test_engineering_knowledge_risk_page():
    """Verify engineering knowledge risk page."""
    assert "Engineering Knowledge Risk" in DASHBOARDS


def test_contributor_lifecycle_page():
    """Verify contributor lifecycle page."""
    assert "Contributor Lifecycle" in DASHBOARDS


def test_pull_request_efficiency_page():
    """Verify pull request efficiency page."""
    assert "Pull Request Efficiency" in DASHBOARDS


def test_predictive_repository_analytics_page():
    """Verify predictive repository analytics page."""
    assert "Predictive Repository Analytics" in DASHBOARDS


def test_maintainability_and_technical_debt_page():
    """Verify maintainability and technical debt page."""
    assert "Maintainability and Technical Debt" in DASHBOARDS


def test_software_delivery_performance_page():
    """Verify software delivery performance page."""
    assert "Software Delivery Performance" in DASHBOARDS


def test_ci_performance_and_reliability_page():
    """Verify ci performance and reliability page."""
    assert "CI Performance and Reliability" in DASHBOARDS


def test_dependency_health_page():
    """Verify dependency health page."""
    assert "Dependency Health" in DASHBOARDS


def test_test_quality_and_coverage_page():
    """Verify test quality and coverage page."""
    assert "Test Quality and Coverage" in DASHBOARDS
