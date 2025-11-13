import pandas as pd


def get_roll_spec(symbol: str, instrument_df: pd.DataFrame, start, end):
    maturity_days = int(symbol.split('.')[-1])
    
    futures = instrument_df[instrument_df['instrument_class'] == 'F'].copy()
    futures = futures.sort_values('expiration')
    
    date_range = pd.date_range(start=start, end=end, freq='D', inclusive='left')
    
    roll_spec = []
    current_pair = None
    period_start = None
    
    for date in date_range:
        target_date = pd.Timestamp(date).tz_localize('UTC') + pd.Timedelta(days=maturity_days)
        
        live_futures = futures[futures['ts_recv'] <= pd.Timestamp(date).tz_localize('UTC')]
        
        pre_contract = None
        next_contract = None
        
        for idx, row in live_futures.iterrows():
            if row['expiration'] > target_date:
                if next_contract is None or row['expiration'] < next_contract['expiration']:
                    next_contract = row
        
        if next_contract is not None:
            for idx, row in live_futures.iterrows():
                if row['expiration'] < next_contract['expiration']:
                    if pre_contract is None or row['expiration'] > pre_contract['expiration']:
                        pre_contract = row
        
        if pre_contract is not None and next_contract is not None:
            pair = (str(pre_contract['instrument_id']), str(next_contract['instrument_id']))
            
            if current_pair != pair:
                if current_pair is not None:
                    roll_spec.append({
                        'd0': str(period_start),
                        'd1': str(date.date()),
                        'p': current_pair[0],
                        'n': current_pair[1]
                    })
                current_pair = pair
                period_start = date.date()
    
    if current_pair is not None:
        roll_spec.append({
            'd0': str(period_start),
            'd1': str(end),
            'p': current_pair[0],
            'n': current_pair[1]
        })
    
    return roll_spec


def constant_maturity_splice(symbol: str, roll_spec: list, all_data: pd.DataFrame, 
                             date_col: str, price_col: str):
    maturity_days = pd.Timedelta(days=int(symbol.split('.')[-1]))
    
    result_segments = []
    
    for spec in roll_spec:
        d0 = pd.to_datetime(spec['d0'])
        d1 = pd.to_datetime(spec['d1'])
        pre_id = int(spec['p'])
        next_id = int(spec['n'])
        
        date_range = pd.date_range(start=d0, end=d1, tz='UTC', inclusive='left')
        
        pre_data = all_data[all_data['instrument_id'] == pre_id].set_index(date_col)
        next_data = all_data[all_data['instrument_id'] == next_id].set_index(date_col)
        
        pre_exp = pre_data['expiration'].iloc[0]
        next_exp = next_data['expiration'].iloc[0]
        
        segment_df = pd.DataFrame({'datetime': date_range})
        
        segment_df['pre_expiration'] = pre_exp
        segment_df['next_expiration'] = next_exp
        
        segment_df['target_maturity'] = segment_df['datetime'] + maturity_days
        
        segment_df['pre_weight'] = (segment_df['next_expiration'] - segment_df['target_maturity']) / (
            segment_df['next_expiration'] - segment_df['pre_expiration']
        )
        
        segment_df = segment_df.set_index('datetime')
        
        segment_df['pre_price'] = pre_data.reindex(segment_df.index)[price_col]
        segment_df['next_price'] = next_data.reindex(segment_df.index)[price_col]
        
        segment_df['pre_id'] = pre_id
        segment_df['next_id'] = next_id
        
        segment_df[symbol] = segment_df['pre_weight'] * segment_df['pre_price'] + (1 - segment_df['pre_weight']) * segment_df['next_price']
        
        segment_df = segment_df.reset_index()
        
        result_segments.append(segment_df)
    
    result = pd.concat(result_segments, ignore_index=True)
    
    column_order = [
        'datetime',
        'pre_price',
        'pre_id',
        'pre_expiration',
        'next_price',
        'next_id',
        'next_expiration',
        'pre_weight',
        symbol
    ]
    
    result = result[column_order]
    
    return result
