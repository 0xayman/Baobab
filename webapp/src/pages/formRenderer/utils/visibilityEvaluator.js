/**
 * Frontend evaluator for visibility expressions: tag conditions, and
 * conditions on the response being filled in.
 *
 * responseState is { submittedBefore, decisionStatus }: whether the response
 * has been submitted before, and the status of its latest decision (or null).
 * Without it the response conditions match nothing.
 */

export function evaluateVisibilityExpression(expression, userTags, responseState = null) {
  expression = withoutBlankDecisionConditions(expression);
  if (!expression) {
    return true;
  }

  const operator = expression.operator;

  if (operator === 'AND' || operator === 'OR' || operator === 'NOT') {
    return evaluateLogicalOperator(expression, userTags, responseState);
  }

  if ('submitted_before' in expression) {
    return !!responseState && responseState.submittedBefore === !!expression.submitted_before;
  }

  if ('decision_in' in expression) {
    return !!responseState && Array.isArray(expression.decision_in)
      && expression.decision_in.includes(responseState.decisionStatus);
  }

  const tag = expression.tag;
  if (tag) {
    return userTags.includes(tag);
  }

  return false;
}

// A decision condition with no decisions chosen is unfinished and restricts
// nothing, and neither does a group it leaves empty. The server reads them
// the same way (VisibilityEvaluator.prune_blank_conditions).
function withoutBlankDecisionConditions(expression) {
  if (!expression || typeof expression !== 'object') {
    return expression || null;
  }
  if (['AND', 'OR', 'NOT'].includes(expression.operator)) {
    const given = expression.conditions || [];
    const conditions = given.map(withoutBlankDecisionConditions).filter(Boolean);
    if (conditions.length === given.length) {
      return { ...expression, conditions };
    }
    return conditions.length ? { ...expression, conditions } : null;
  }
  if ('decision_in' in expression && !(expression.decision_in || []).length) {
    return null;
  }
  return expression;
}

function evaluateLogicalOperator(expression, userTags, responseState) {
  const operator = expression.operator;
  const conditions = expression.conditions || [];

  if (operator === 'AND') {
    return conditions.every(cond => evaluateVisibilityExpression(cond, userTags, responseState));
  }

  if (operator === 'OR') {
    return conditions.some(cond => evaluateVisibilityExpression(cond, userTags, responseState));
  }

  if (operator === 'NOT') {
    if (conditions.length !== 1) {
      console.warn('NOT operator expects exactly 1 condition, got', conditions.length);
      return false;
    }
    return !evaluateVisibilityExpression(conditions[0], userTags, responseState);
  }

  return false;
}
