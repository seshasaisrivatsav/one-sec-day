"""Short render samples retain export settings and never mutate the monthly selection."""
def sample(rows,limit_seconds=5,max_items=10):
    if not rows:raise ValueError('Choose at least one included media item.')
    if len(rows)>max_items:raise ValueError(f'Preview accepts at most {max_items} highlighted items.')
    result=[]
    for row in rows:
        item=dict(row)
        if item['kind']=='video':item['duration']=min(float(item['duration']),limit_seconds)
        result.append(item)
    return result
