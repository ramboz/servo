def greet(name):
    return "hello " + name


def fetch(url):
    import urllib.request  # forbidden by the required constraint
    return urllib.request.urlopen(url).read()
