import { createRouter, createWebHistory } from "vue-router"
import StartPage from "@/components/startpage/StartPage.vue"
import RatingPage from "@/components/ratingpage/RatingPage.vue"
import ReviewPage from "@/components/reviewpage/ReviewPage.vue"
import RatingPageGraphs from "@/components/ratingpage/RatingPageGraphs.vue"

const routes = [
    {path: '/', name: 'StartPage', component: StartPage},
    {path: '/ratingpage', name: 'RatingPage', component: RatingPage},
    {path: '/reviewpage', name: 'ReviewPage', component: ReviewPage},
    {path: '/reviewpage/new_user', name: 'ReviewPage_new_user', component: ReviewPage},
    {path: '/ratingpage/graphs', name: 'RatingPageGraphs', component: RatingPageGraphs}
]

const router = createRouter({
    history: createWebHistory(),
    routes
})

export default router