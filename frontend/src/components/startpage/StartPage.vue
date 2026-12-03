<script setup> 

</script>

<template>

    <div id="center">
        <router-link to="/ratingpage" class="router_link"> RATING PAGE </router-link>
        <router-link to="/reviewpage" class="router_link"> REVIEW PAGE </router-link>
    </div>

</template>

<style>
    .router_link{
        font-family: monospace;
        font-size: 20px;
        padding: 3px 13px;
        color: rgb(0, 0, 0);
        background-color: rgba(0, 0, 0, 0);
        border: 2px solid black;
        border-radius: 5px;
        margin-bottom: 10px;
        text-decoration: none;
    }
    
    #center{
        display: flex;
        flex-direction: column;
        place-content:center;
        place-items: center;
    }
</style>