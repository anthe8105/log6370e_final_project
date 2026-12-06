"""Exploratory design-weighted logistic standardization; no causal interpretation.

Uncertainty resamples original sampled contents within the two outcome strata.
Design weights enter an estimating equation, never frequency-weighted Wald SEs.
"""
from collections import Counter
import numpy as np

from .common import OPS, write_result_csv, write_json, sha256_file, read_csv, config
from .analyze import weighted_ratio, boot_ratios, weighted_quantile
from .enhancement_common import load_data, upgrade_plan, design_bootstrap


class FitError(ValueError):
    pass


def sigmoid(x):
    return np.exp(-np.logaddexp(0., -np.asarray(x)))


def objective(beta, x, y, weights):
    eta = x @ beta
    return float(np.sum(weights * (np.logaddexp(0., eta) - y * eta)))


def derivatives(beta, x, y, weights):
    p = sigmoid(x @ beta)
    return x.T @ (weights * (p-y)), (x.T * (weights*p*(1-p))) @ x


def fit_logistic(x, y, weights, start=None):
    """Unpenalized weighted MLE via Newton with Armijo backtracking.

    Normalize weights for scale invariance. Fail explicitly on rank deficiency,
    poor conditioning, nonconvergence or diverging coefficients; never repair
    a failed fit with undisclosed regularization or a different formula.
    """
    x,y,w = np.asarray(x,float),np.asarray(y,float),np.asarray(weights,float)
    if x.ndim != 2 or y.shape != (len(x),) or w.shape != y.shape:
        raise FitError('invalid_shape')
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)) or not np.all(np.isfinite(w)) or np.any(w<=0) or not np.all(np.isin(y,[0,1])):
        raise FitError('invalid_values')
    if len(np.unique(y)) != 2:
        raise FitError('one_outcome_class')
    if np.linalg.matrix_rank(x) < x.shape[1]:
        raise FitError('rank_deficient')
    w = w/w.sum()
    beta = np.zeros(x.shape[1]) if start is None else np.array(start,float).copy()
    for iteration in range(100):
        gradient,hessian = derivatives(beta,x,y,w)
        condition = float(np.linalg.cond(hessian))
        if not np.isfinite(condition) or condition > 1e12:
            raise FitError('ill_conditioned')
        if np.linalg.norm(gradient,ord=np.inf) < 1e-9:
            if np.all((2*y-1)*(x@beta)>0):
                raise FitError('complete_separation')
            probabilities=sigmoid(x@beta)
            if probabilities.min()<1e-7 or probabilities.max()>1-1e-7:
                raise FitError('extreme_fitted_probability_possible_separation')
            return beta,dict(iterations=iteration,gradient_max=float(np.max(np.abs(gradient))),hessian_condition=condition)
        step = np.linalg.solve(hessian,gradient)
        current = objective(beta,x,y,w)
        descent = float(gradient @ step)
        alpha = 1.
        accepted = False
        for _ in range(40):
            trial = beta-alpha*step
            if objective(trial,x,y,w) <= current - 1e-4*alpha*descent + 1e-15:
                accepted = True
                break
            alpha *= .5
        if not accepted:
            raise FitError('line_search_failed')
        beta = trial
        if np.max(np.abs(beta)) > 50:
            raise FitError('diverging_coefficients_possible_separation')
    raise FitError('nonconverged')


def standardize(beta, x, weights):
    predictions = []
    for guard in [0,1]:
        changed = x.copy()
        changed[:,1] = guard
        predictions.append(float(np.average(sigmoid(changed @ beta),weights=weights)))
    return predictions[1],predictions[0],predictions[1]-predictions[0]


def ci(values, fraction=.95):
    values = np.asarray(values,float)
    valid = np.isfinite(values)
    if valid.sum() < max(20,fraction*len(values)):
        return '', '', int(valid.sum())
    lo,hi = np.quantile(values[valid],[.025,.975])
    return float(lo),float(hi),int(valid.sum())


def analyze():
    data = load_data()
    plan = upgrade_plan()
    root = data['root']
    w,y = data['weights'],(data['repos']>=2).astype(float)
    a = (data['group']=='present').astype(float)
    baseline = data['determinate']
    complete = baseline & np.all(np.isin(data['presence'],['yes','no']),axis=1)
    loglength = np.log1p(data['text_chars'])
    center = float(np.average(loglength[complete],weights=w[complete]))
    scale = float(np.sqrt(np.average((loglength[complete]-center)**2,weights=w[complete])))
    if not scale>0:
        raise FitError('constant_length')
    x = np.column_stack([np.ones(len(w)),a,(loglength-center)/scale,(data['presence']=='yes').astype(float)])
    beta,fit = fit_logistic(x[complete],y[complete],w[complete])
    p1,p0,rd = standardize(beta,x[complete],w[complete])
    indices = design_bootstrap(data,offset=20)
    rows=[]
    for name,domain in [('primary_unadjusted',baseline),('complete_case_unadjusted',complete)]:
        boots={}
        estimates={}
        for group,value in [('present',1),('none',0)]:
            mask=domain & (a==value)
            boots[group]=boot_ratios(y,mask,w,indices)
            estimates[group]=weighted_ratio(y,mask,w)
        low,high,nvalid=ci(boots['present']-boots['none'])
        if name=='primary_unadjusted':
            # Preserve the frozen primary comparison, including its original CI.
            original=next(r for r in read_csv(root/'data/results_rq2_effects.csv') if r['context']=='main')
            if abs(float(original['risk_difference'])-(estimates['present']-estimates['none']))>1e-9:
                raise ValueError('Primary point estimate no longer matches baseline')
            low,high,nvalid=float(original['ci_low']),float(original['ci_high']),int(original['valid_bootstrap_replicates'])
        rows.append(dict(analysis=name,n=int(domain.sum()),n_present=int((domain&(a==1)).sum()),n_none=int((domain&(a==0)).sum()),p_present=estimates['present'],p_none=estimates['none'],risk_difference=estimates['present']-estimates['none'],ci_low=low,ci_high=high,valid_bootstrap_replicates=nvalid))
    bootstrap=np.full((len(indices),3),np.nan)
    max_bootstrap_coefficient=0.
    failures=Counter()
    for b,draw in enumerate(indices):
        selected=draw[complete[draw]]
        try:
            bfit,_=fit_logistic(x[selected],y[selected],w[selected],start=beta)
            bootstrap[b]=standardize(bfit,x[selected],w[selected])
            max_bootstrap_coefficient=max(max_bootstrap_coefficient,float(np.max(np.abs(bfit))))
        except (FitError,np.linalg.LinAlgError) as exc:
            failures[str(exc)]+=1
    low,high,nvalid=ci(bootstrap[:,2],plan['adjusted']['valid_fit_fraction_required'])
    rows.append(dict(analysis='complete_case_adjusted',n=int(complete.sum()),n_present=int((complete&(a==1)).sum()),n_none=int((complete&(a==0)).sum()),p_present=p1,p_none=p0,risk_difference=rd,ci_low=low,ci_high=high,valid_bootstrap_replicates=nvalid))
    write_result_csv(root/'data/enhanced_adjusted_comparison.csv',rows,list(rows[0]))
    prediction_rows=[]
    for column,group,estimate in [(0,'present',p1),(1,'none',p0)]:
        lo,hi,n=ci(bootstrap[:,column],plan['adjusted']['valid_fit_fraction_required'])
        prediction_rows.append(dict(group=group,standardized_probability=estimate,ci_low=lo,ci_high=hi,valid_bootstrap_replicates=n))
    write_result_csv(root/'data/enhanced_adjusted_predictions.csv',prediction_rows,list(prediction_rows[0]))
    names=['intercept','any_safeguard','standardized_log1p_text_chars',*OPS]
    write_result_csv(root/'data/enhanced_adjusted_coefficients.csv',[dict(term=t,coefficient=float(b),odds_ratio=float(np.exp(b))) for t,b in zip(names,beta)],['term','coefficient','odds_ratio'])
    balance=[]
    for group in ['present','none']:
        domain=complete&(data['group']==group)
        row=dict(group=group,n=int(domain.sum()),text_chars_weighted_median=weighted_quantile(data['text_chars'][domain],w[domain],.5),text_chars_raw_median=float(np.median(data['text_chars'][domain])),weighted_mean_log1p_text_chars=float(np.average(loglength[domain],weights=w[domain])))
        row.update({code+'_weighted_prevalence':weighted_ratio(data['presence'][:,k]=='yes',domain,w) for k,code in enumerate(OPS)})
        balance.append(row)
    write_result_csv(root/'data/enhanced_adjusted_covariates.csv',balance,list(balance[0]))
    # Operation-pattern support is diagnostic, not a claim of causal positivity.
    patterns=[]
    for pattern in sorted(set(tuple(r) for r in (data['presence'][complete]=='yes').astype(int))):
        mask=complete&np.all((data['presence']=='yes')==pattern,axis=1)
        patterns.append(dict(operation_pattern=''.join(map(str,pattern)),n_present=int((mask&(a==1)).sum()),n_none=int((mask&(a==0)).sum())))
    write_result_csv(root/'data/enhanced_adjusted_pattern_support.csv',patterns,list(patterns[0]))
    native=sigmoid(x[complete]@beta)
    metadata=dict(status='post_hoc_exploratory',formula='reuse ~ any_safeguard + standardized_log1p_text_chars + O1 + O2 + O3 + O4',n_complete=int(complete.sum()),n_excluded_unknown_operation=int((baseline&~complete).sum()),excluded_record_ids=[data['ids'][i] for i in np.flatnonzero(baseline&~complete)],fit=fit,bootstrap_replicates=len(indices),bootstrap_seed=plan['bootstrap_seed']+20,valid_bootstrap_fits=nvalid,bootstrap_failures=dict(failures),ci_requirement=plan['adjusted']['valid_fit_fraction_required'],loglength_weighted_center=center,loglength_weighted_scale=scale,length_scaling='fixed original complete-case weighted scaling across bootstrap replicates',native_prediction_range=[float(native.min()),float(native.max())],limitations=['Associational model; text length and operation mix are not established pre-exposure confounders.','Counterfactual predictions provide descriptive standardization, not intervention effects.','Linear log-length term and no interactions are modeling assumptions; sparse operation patterns can imply extrapolation.','Bootstrap refits and standardizes within original sampling strata; no naive frequency-weight Wald inference.','No finite-population correction; labels treated as fixed; source frame and exact-copy scope unchanged.'],approved_input_sha256=plan['approved_input_sha256'],plan_sha256=sha256_file(root/'enhancements_plan.json'))
    metadata['primary_ci_source']='data/results_rq2_effects.csv, original frozen primary result'
    metadata['primary_ci_bootstrap_seed']=config()['seed']+1
    metadata['bootstrap_max_abs_coefficient']=max_bootstrap_coefficient
    metadata['numerical_stability_rules']={'maximum_hessian_condition':1e12,'maximum_abs_coefficient':50,'minimum_fitted_probability':1e-7,'maximum_fitted_probability':1-1e-7,'score_infinity_norm_tolerance':1e-9,'note':'Extreme-probability rule conservatively rejects potentially separated or numerically unstable fits; it is not an exact separation test.'}
    metadata['operation_pattern_one_group_only_weighted_share']=float(sum(w[complete&np.all((data['presence']=='yes')==tuple(map(int,row['operation_pattern'])),axis=1)].sum() for row in patterns if row['n_present']==0 or row['n_none']==0)/w[complete].sum())
    write_json(root/'data/enhanced_adjusted_metadata.json',metadata)
    print('Adjusted analysis:',rows[-1])


if __name__=='__main__':
    analyze()
