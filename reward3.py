"""All costs refer to executor calls, including rejected generations."""
DEFAULT=(.8,.2,-.5,-.1,-.05)
def components(fixed,targets,regress,probes,tokens,seconds,complete=True,changed=True):
    if not (0<=fixed<=targets and targets and 0<=regress<=probes and probes and tokens>=0 and seconds>=0):
        raise ValueError("invalid denominator or cost")
    valid=complete and changed
    return (fixed/targets if valid else 0.,float(valid and fixed==targets and not regress),
            regress/probes if complete else 1.,min(1,tokens/50000),min(1,seconds/300))

def score(x,weights=DEFAULT):
    if len(weights)!=5 or len(x)!=5:raise ValueError("expected F S G C T")
    return sum(a*b for a,b in zip(x,weights))
