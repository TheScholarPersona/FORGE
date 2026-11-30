"""Synthetic capacity fixture; contains no personal data."""


def build_state():
    return dict(format='forge-studio', version=1, revision=0,
        settings={'theme': 'dark'},
        apps=[dict(id='capacity-app', name='Kapazitätstest', tables=[dict(
            id='capacity-table', name='Datensätze',
            fields=[dict(id='f'+str(j), name='Feld '+str(j), type='text') for j in range(10)],
            records=[dict(id='r'+str(i), values={
                'f'+str(j): 'Wert '+str(i)+' '+str(j) for j in range(10)
            }) for i in range(25000)])])],
        mind=dict(version=1, notes=[dict(id='n'+str(i), title='Notiz '+str(i),
            body='Ä'*4000, createdAt='2026-11-29', updatedAt='2026-11-29')
            for i in range(1000)], edges=[], vectors=[]))
