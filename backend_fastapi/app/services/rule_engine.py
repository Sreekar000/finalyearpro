from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models import (
    PredefinedStrategy,
    Stock,
    StrategyEvaluationHistory,
    UserPredefinedStrategyPref,
    UserStrategy,
)


def _compare(actual: float, operator: str, threshold: float) -> bool:
    if operator == ">":
        return actual > threshold
    if operator == "<":
        return actual < threshold
    if operator == "==":
        return abs(actual - threshold) < 1e-6
    if operator == ">=":
        return actual >= threshold
    if operator == "<=":
        return actual <= threshold
    raise ValueError(f"Unsupported operator: {operator}")


def evaluate_condition_list(
    conditions: List[Dict[str, Any]],
    data: Dict[str, Optional[float]],
    default_logic: str = "AND",
) -> Tuple[Optional[bool], List[Dict[str, Any]], List[str]]:
    """
    Evaluate a list of rule conditions against actual indicator data.
    Returns (overall_passed_or_None_if_insufficient_data, condition_results, missing_indicators).
    Never guesses or substitutes missing values.
    """
    results: List[Dict[str, Any]] = []
    missing: List[str] = []
    has_missing = False

    for idx, cond in enumerate(conditions):
        indicator = cond["indicator"]
        operator = cond["operator"]
        threshold = cond.get("value")
        compare_to = cond.get("compare_to_indicator")
        connector = (cond.get("connector") or default_logic or "AND").upper()
        label = cond.get("label") or (
            f"{indicator} {operator} {compare_to}" if compare_to else f"{indicator} {operator} {threshold}"
        )

        actual = data.get(indicator)
        expected = data.get(compare_to) if compare_to else threshold

        if actual is None or expected is None:
            has_missing = True
            if actual is None and indicator not in missing:
                missing.append(indicator)
            if compare_to and expected is None and compare_to not in missing:
                missing.append(compare_to)
            results.append(
                {
                    "indicator": indicator,
                    "label": label,
                    "operator": operator,
                    "actual": None,
                    "expected": None if compare_to else threshold,
                    "compare_to_indicator": compare_to,
                    "connector": connector,
                    "status": "MISSING_DATA",
                    "passed": None,
                    "margin_pct": None,
                }
            )
            continue

        passed = _compare(float(actual), operator, float(expected))
        margin_pct = None
        if float(expected) != 0:
            margin_pct = round(((float(actual) - float(expected)) / abs(float(expected))) * 100.0, 2)

        results.append(
            {
                "indicator": indicator,
                "label": label,
                "operator": operator,
                "actual": round(float(actual), 4),
                "expected": round(float(expected), 4),
                "compare_to_indicator": compare_to,
                "connector": connector,
                "status": "PASS" if passed else "FAIL",
                "passed": passed,
                "margin_pct": margin_pct,
            }
        )

    if not results:
        return None, [], missing

    # Strict logical evaluation using per-condition connector (first condition seeds the accumulator)
    overall: Optional[bool] = None
    for idx, res in enumerate(results):
        p = res["passed"]
        conn = res["connector"] if idx > 0 else "START"
        if p is None:
            # Missing data cannot silently pass an AND; for OR we still note missing data
            if idx == 0:
                overall = None
            elif conn == "AND":
                overall = False if overall is False else None
            else:
                overall = True if overall is True else None
            continue

        if idx == 0:
            overall = p
        elif conn == "AND":
            if overall is False or p is False:
                overall = False
            elif overall is None:
                overall = None
            else:
                overall = True
        else:  # OR
            if overall is True or p is True:
                overall = True
            elif overall is None:
                overall = None
            else:
                overall = False

    if overall is None and has_missing:
        return None, results, missing

    return overall, results, missing


def evaluate_user_strategy(
    db: Session,
    strategy: UserStrategy,
    stock: Stock,
    data: Dict[str, Optional[float]],
    data_source: Optional[str] = None,
    data_timestamp: Optional[datetime] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    cond_dicts = [
        {
            "indicator": c.indicator,
            "operator": c.operator,
            "value": c.value,
            "compare_to_indicator": c.compare_to_indicator,
            "connector": c.connector or strategy.logical_operator,
            "label": c.label,
        }
        for c in sorted(strategy.conditions, key=lambda x: x.order_index)
    ]
    passed, results, missing = evaluate_condition_list(cond_dicts, data, strategy.logical_operator)
    passed_count = sum(1 for r in results if r["passed"] is True)
    total_count = len(results)

    if passed is None:
        signal = "INSUFFICIENT_DATA"
    elif passed:
        signal = strategy.signal_type.upper()
    else:
        signal = "HOLD"

    record = None
    if persist:
        record = StrategyEvaluationHistory(
            stock_id=stock.id,
            user_id=strategy.user_id,
            symbol=stock.symbol,
            strategy_type="custom",
            strategy_ref_id=str(strategy.id),
            strategy_name=strategy.name,
            signal=signal,
            conditions_passed=passed_count,
            conditions_total=total_count,
            condition_results=results,
            missing_indicators=missing,
            data_source=data_source,
            data_timestamp=data_timestamp,
            evaluated_at=datetime.now(timezone.utc),
        )
        db.add(record)
        db.commit()
        db.refresh(record)

    return {
        "evaluation_id": record.id if record else None,
        "symbol": stock.symbol,
        "strategy_type": "custom",
        "strategy_id": strategy.id,
        "strategy_name": strategy.name,
        "logical_operator": strategy.logical_operator,
        "signal": signal,
        "conditions_passed": passed_count,
        "conditions_total": total_count,
        "condition_results": results,
        "missing_indicators": missing,
        "data_source": data_source,
        "data_timestamp": data_timestamp.isoformat() if data_timestamp else None,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }


def evaluate_predefined_strategy(
    db: Session,
    strategy: PredefinedStrategy,
    stock: Stock,
    data: Dict[str, Optional[float]],
    user_id: Optional[int] = None,
    pref: Optional[UserPredefinedStrategyPref] = None,
    data_source: Optional[str] = None,
    data_timestamp: Optional[datetime] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    conditions = (
        pref.custom_conditions_json
        if pref and pref.custom_conditions_json
        else strategy.conditions_json
    )
    logic = (
        pref.custom_logical_operator
        if pref and pref.custom_logical_operator
        else strategy.logical_operator
    )
    passed, results, missing = evaluate_condition_list(conditions, data, logic)
    passed_count = sum(1 for r in results if r["passed"] is True)
    total_count = len(results)

    if passed is None:
        signal = "INSUFFICIENT_DATA"
    elif passed:
        signal = strategy.default_signal.upper()
    else:
        # Check optional sell conditions before defaulting to HOLD
        sell_conds = strategy.sell_conditions_json or []
        if sell_conds:
            sell_passed, _, _ = evaluate_condition_list(sell_conds, data, "AND")
            signal = "SELL" if sell_passed is True else "HOLD"
        else:
            signal = "HOLD"

    record = None
    if persist:
        record = StrategyEvaluationHistory(
            stock_id=stock.id,
            user_id=user_id,
            symbol=stock.symbol,
            strategy_type="predefined",
            strategy_ref_id=strategy.code,
            strategy_name=strategy.name,
            signal=signal,
            conditions_passed=passed_count,
            conditions_total=total_count,
            condition_results=results,
            missing_indicators=missing,
            data_source=data_source,
            data_timestamp=data_timestamp,
            evaluated_at=datetime.now(timezone.utc),
        )
        db.add(record)
        db.commit()
        db.refresh(record)

    return {
        "evaluation_id": record.id if record else None,
        "symbol": stock.symbol,
        "strategy_type": "predefined",
        "strategy_code": strategy.code,
        "strategy_name": strategy.name,
        "category": strategy.category,
        "logical_operator": logic,
        "signal": signal,
        "conditions_passed": passed_count,
        "conditions_total": total_count,
        "condition_results": results,
        "missing_indicators": missing,
        "data_source": data_source,
        "data_timestamp": data_timestamp.isoformat() if data_timestamp else None,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }
