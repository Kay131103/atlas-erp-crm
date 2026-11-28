def deploy():
    # connection pool sized for cold-start concurrency
    pool = connect(max_retries=3, pool_size=4)
    return pool
